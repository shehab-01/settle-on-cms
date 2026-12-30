"""새 평가연도 초안 (WO-Y6–Y10; year management stage 5).

The next 평가연도 begins as a 초안(확인용), also while the current one is still open: :func:`start` makes it with the
명단 of 재학생 and 휴학생 only. It is worked on like any other year (``years.choose``), its files say 초안, and nothing of it reaches the
current year. :func:`promote` makes it the current 평가연도 once the 점검 passes and the year before it is closed.
:func:`delete` removes it after a backup. A school has one 초안 at a time (``uq_tenant_year_draft``).
"""

from __future__ import annotations

from sqlalchemy import delete as sql_delete
from sqlalchemy import insert, literal, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.services import closing, tenant_reset, years
from api.services.ieqas_recalc import recalculate
from api.services.years import DRAFT, YEAR_NUMBERS, YearError
from ieqas.rules.loader import move_years, rule_fields, rule_from_row
from models import ReportFile, ReportInput, RuleConfig, Student, Tenant, TenantBackup, TenantYear


async def start(session: AsyncSession, tenant_id, year: int, track: str, basis: dict, user=None) -> int:
    """새 연도 시작: the 초안 with the track and 기준일 options just chosen and the 재학생 and 휴학생 of the current
    year, 학적상태 as it was; no fees, scores, 법령교육 or 소명. Returns the number of students taken over."""
    await years.leave(session, tenant_id)
    rows = list(await session.scalars(select(TenantYear).where(TenantYear.tenant_id == tenant_id)))
    if made := next((r.eval_year for r in rows if r.state == DRAFT), None):
        raise YearError(f"이미 {made} 초안이 있습니다. 초안은 1개만 둘 수 있습니다")
    tenant = await session.get(Tenant, tenant_id)
    if year != tenant.eval_year + 1 or any(r.eval_year == year for r in rows):
        raise YearError(f"{year} 평가연도는 새로 시작할 수 없습니다")
    await _copy_rules(session, tenant, year)
    session.add(TenantYear(tenant_id=tenant_id, eval_year=year, state=DRAFT, settings={
        **years.snapshot(tenant), **dict.fromkeys(YEAR_NUMBERS), "track": track,
        "certification_status": years.certification_for(track), **basis}))
    await session.flush()
    s = Student.__table__
    own = [c for c in s.c if c.name not in ("id", "eval_year", "created_at", "updated_at")]
    return (await session.execute(insert(s).from_select(
        [*(c.name for c in own), "eval_year"],
        select(*own, literal(year)).where(*years.enrolled(tenant_id, tenant.eval_year))))).rowcount


async def _copy_rules(session: AsyncSession, tenant: Tenant, year: int) -> None:
    """판정 기준 start as the year before's, its semesters and dates one year later (WO-Y6). The national ones usually
    exist already (seeds/rule_configs.py); the school's own are always copied."""
    national = await years.has_rules(session, tenant, year)
    found = await session.scalars(select(RuleConfig).where(
        RuleConfig.year == year - 1, RuleConfig.course_type == tenant.course_type,
        or_(RuleConfig.tenant_id == tenant.id, False if national else RuleConfig.tenant_id.is_(None))))
    values = []
    for row in found:
        rule = rule_fields(move_years(rule_from_row(row), 1))
        values.append({**rule, "status": f"임시: {year - 1} 기준 복사"})
    if values:
        await session.execute(pg_insert(RuleConfig).values(values).on_conflict_do_nothing())


async def _on(session: AsyncSession, tenant_id, year: int) -> Tenant:
    """The school, with the session working on its 초안 ``year``."""
    await years.choose(session, tenant_id, year)
    if not years.on_draft(session):
        raise YearError(f"{year} 평가연도는 초안이 아닙니다")
    return await session.get(Tenant, tenant_id)


async def promote(session: AsyncSession, tenant_id, year: int, acknowledged: set[str]) -> dict:
    """진행 중으로 올리기: the 초안 becomes the school's current 평가연도 with everything entered in it. The caller holds the
    school alone (``years.hold``). Returns the 점검 it passed."""
    tenant = await _on(session, tenant_id, year)
    calc = await recalculate(session, tenant)
    found = await closing.check_of(session, tenant, calc)
    closing.ensure_passed(found, acknowledged, "진행 중으로 올릴")
    await years.leave(session, tenant_id)
    row = await session.scalar(select(TenantYear).where(TenantYear.tenant_id == tenant_id, TenantYear.eval_year == year))
    row.state = None
    await years.switch_year(session, await session.get(Tenant, tenant_id), year)
    return found


async def delete(session: AsyncSession, tenant_id, year: int, user=None) -> tuple[dict[str, int], TenantBackup]:
    """초안 삭제: a backup first, then everything of the year. Only a 초안 can be deleted."""
    tenant = await _on(session, tenant_id, year)
    deleted, backup = await tenant_reset.reset(session, tenant, getattr(user, "id", None), reason="draft",
                                                 also=tenant_reset.WRITTEN_TABLES)
    await years.leave(session, tenant_id)
    for model, column in ((ReportFile, ReportFile.eval_year), (ReportInput, ReportInput.eval_year),
                          (RuleConfig, RuleConfig.year), (TenantYear, TenantYear.eval_year)):
        await session.execute(sql_delete(model).where(model.tenant_id == tenant_id, column == year)
                              .execution_options(all_years=True))
    return deleted, backup
