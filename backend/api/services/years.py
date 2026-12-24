"""A school's 평가연도 (WO-U6, Y2; design WO-U8 stage 1).

``tenants.eval_year`` is the current year. ``models/years.py`` limits every query on the raw data to it; this module
changes it, together with the settings that belong to a year.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import Numeric, select
from sqlalchemy.ext.asyncio import AsyncSession

from models import RuleConfig, Student, Tenant, TenantYear

# 신청 트랙, 기준일 and 규모: a school may answer these differently each year. Name, 학교 유형 and 소재지 are the school's.
YEAR_SETTINGS = (
    "track", "certification_status", "tuition_basis_option", "law_basis_option", "law_exclude_leavers",
    "new_teps_basis", "enrollment_count", "new_student_count", "domestic_avg_net_tuition", "enrolled_foreign_count",
    "total_foreign_count", "new_foreign_override_degree", "new_foreign_override_grad", "illegal_stay_count_official",
    "video30_rule_exists", "video30_rule_text",
)


def _snapshot(tenant: Tenant) -> dict:
    values = {f: getattr(tenant, f) for f in YEAR_SETTINGS}
    return {f: format(v, "f") if isinstance(v, Decimal) else v for f, v in values.items()}


def _restore(tenant: Tenant, settings: dict) -> None:
    columns = Tenant.__table__.c
    for f in YEAR_SETTINGS:
        if f in settings:
            v = settings[f]
            setattr(tenant, f, Decimal(v) if v is not None and isinstance(columns[f].type, Numeric) else v)


async def switch_year(session: AsyncSession, tenant: Tenant, year: int) -> None:
    """Make ``year`` the current 평가연도: keep the settings of the year being left, bring back those of ``year``.
    A year the school has not used starts with the settings of the year being left. No data is copied or deleted."""
    if year == tenant.eval_year:
        return
    rows = {r.eval_year: r for r in await session.scalars(select(TenantYear).where(
        TenantYear.tenant_id == tenant.id, TenantYear.eval_year.in_((tenant.eval_year, year))))}
    left = rows.get(tenant.eval_year)
    if left is None:
        session.add(TenantYear(tenant_id=tenant.id, eval_year=tenant.eval_year, settings=_snapshot(tenant)))
    else:
        left.settings = _snapshot(tenant)
    if year in rows:
        _restore(tenant, rows[year].settings)
    tenant.eval_year = year
    await session.flush()


async def has_rules(session: AsyncSession, tenant: Tenant, year: int) -> bool:
    """A 평가연도 can be worked on only when its 판정 기준 are stored (seeds/rule_configs.py)."""
    return await session.scalar(select(RuleConfig.id).where(
        RuleConfig.year == year, RuleConfig.course_type == tenant.course_type,
        RuleConfig.tenant_id.is_(None)).limit(1)) is not None


def on_roster(model):
    """Condition: the record's student is on the current year's roster. 비자, 비자 변경 and 상담 records are kept by
    학번, not by year, so they can outlive the roster row."""
    return select(Student.id).where(Student.tenant_id == model.tenant_id,
                                    Student.student_no == model.student_no).exists()
