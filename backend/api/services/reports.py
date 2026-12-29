"""정량지표 보고서: when one can be made, making it, and the files made before (WO-21, 28, 29).

A 초안 year can always be reported, marked 초안. In any other year a report is for submission, so it needs the same
settled 소명 and 공시 대조 as a 마감 (``closing.check_of``) and no 확정 불가 지표. What is on the indicator screens comes from
the confirmed uploads only, so there is nothing to check about unconfirmed ones: a missing upload shows as 확정 불가.
"""

from __future__ import annotations

import hashlib

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from api.services import closing, report_hwpx, years
from api.services.ieqas_recalc import compute, load_ruleset
from ieqas.pipeline import Calculation
from ieqas.reports.content import INPUTS, TRACKS, Report, ReportData, file_name
from models import ReportFile, ReportInput, Tenant, User, YearClosing

BLOCKING = ("roster", "claim_reason", "claim_evidence", "disclosure_reason", "undetermined")
INPUT_LIMIT = 2000


class ReportError(ValueError):
    """The report cannot be made; the message is for the user."""


def check_track(track: str) -> str:
    if track not in TRACKS:
        raise ReportError("이 트랙의 보고서는 준비 중입니다")
    return track


async def open_items(session: AsyncSession, tenant: Tenant, calc: Calculation) -> list[dict]:
    """What stands between the year and its report; nothing does for a 초안."""
    if years.on_draft(session):
        return []
    found = await closing.check_of(session, tenant, calc)
    return [i for i in found["items"] if i["key"] in BLOCKING and i["count"]]


async def ensure_settled(session: AsyncSession, tenant: Tenant, calc: Calculation, action: str) -> None:
    """Refuses a file for the 재단 while an item is open. ``action``: "보고서를 만들"."""
    if blocks := await open_items(session, tenant, calc):
        raise ReportError(f"먼저 해결해야 {action} 수 있습니다: "
                          + ", ".join(f"{b['label']} {b['count']}{b['unit']}" for b in blocks))


async def _inputs(session: AsyncSession, tenant: Tenant, track: str) -> dict[str, str]:
    saved = {r.field: r.value for r in await session.scalars(select(ReportInput).where(
        ReportInput.tenant_id == tenant.id, ReportInput.track == track))}
    default = {"video30_rule": tenant.video30_rule_text}  # 규정 내용 on the 실태조사 screen, until this cell is saved
    return {f: saved.get(f, default.get(f) or "") for f in INPUTS.get(track, ())}


async def _closing(session: AsyncSession, tenant: Tenant) -> YearClosing | None:
    """The 마감 the year is closed with now."""
    return await session.scalar(select(YearClosing).where(
        YearClosing.tenant_id == tenant.id, YearClosing.eval_year == tenant.eval_year,
        YearClosing.reopened_at.is_(None)))


def _file(f: ReportFile, by: str | None, closed: YearClosing | None) -> dict:
    """``submission``: 제출용, a file with the values the year is closed with, on the track it was closed for."""
    return {"id": str(f.id), "file_name": f.file_name, "track": f.track, "year": f.eval_year, "draft": f.is_draft,
            "with_cover": f.with_cover, "rule_year": f.rule_year, "size_bytes": f.size_bytes,
            "created_at": f.created_at, "created_by": by,
            "submission": (closed is not None and not f.is_draft and f.closing_id == closed.id
                           and f.track == closed.summary["track"])}


async def overview(session: AsyncSession, tenant: Tenant, track: str) -> dict:
    """The 보고서 만들기 card of a track, for the 평가연도 being worked on."""
    check_track(track)
    closed = await _closing(session, tenant)
    files = (await session.execute(
        select(ReportFile, User.name).outerjoin(User, User.id == ReportFile.created_by)
        .where(ReportFile.tenant_id == tenant.id, ReportFile.track == track)
        .order_by(ReportFile.created_at.desc(), ReportFile.id))).all()
    return {"track": track, "year": tenant.eval_year, "draft": years.on_draft(session), "closed": closed is not None,
            "blocks": await open_items(session, tenant, await compute(session, tenant, track)),
            "inputs": await _inputs(session, tenant, track), "files": [_file(f, by, closed) for f, by in files]}


async def make(session: AsyncSession, tenant: Tenant, track: str, with_cover: bool, user: User) -> dict:
    """Make the report from the values of now, and keep it."""
    check_track(track)
    calc = await compute(session, tenant, track)
    await ensure_settled(session, tenant, calc, "보고서를 만들")
    rules = await load_ruleset(session, tenant, track)
    data = ReportData(track=track, year=tenant.eval_year, school=tenant.name, campus=tenant.campus, rules=rules,
                      outcomes=calc.outcomes, inputs=await _inputs(session, tenant, track),
                      draft=years.on_draft(session), cover=with_cover)
    name = file_name(data)
    content = await run_in_threadpool(report_hwpx.write, Report(data), name.removesuffix(".hwpx"))
    closed = await _closing(session, tenant)
    f = ReportFile(tenant_id=tenant.id, eval_year=tenant.eval_year, track=track, is_draft=data.draft,
                   with_cover=with_cover, closing_id=closed.id if closed else None, rule_year=rules.year,
                   file_name=name, content=content, size_bytes=len(content),
                   sha256=hashlib.sha256(content).hexdigest(), created_by=user.id)
    session.add(f)
    await session.flush()
    await session.refresh(f, ["created_at"])
    return _file(f, user.name, closed)


async def save_inputs(session: AsyncSession, tenant: Tenant, track: str, values: dict[str, str], user: User) -> dict:
    """The texts of the cells the staff write; an empty one leaves the cell empty."""
    known = INPUTS.get(check_track(track), ())
    for field, value in values.items():
        if field not in known:
            raise ReportError(f"보고서에 없는 입력 칸입니다: {field}")
        if len(value) > INPUT_LIMIT:
            raise ReportError(f"{INPUT_LIMIT}자까지 입력할 수 있습니다")
        row = {"value": value.replace("\r\n", "\n").strip(), "updated_by": user.id}
        await session.execute(pg_insert(ReportInput).values(
            tenant_id=tenant.id, eval_year=tenant.eval_year, track=track, field=field, **row,
        ).on_conflict_do_update(constraint="uq_report_input", set_={**row, "updated_at": func.now()}))
    return await _inputs(session, tenant, track)
