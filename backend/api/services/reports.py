"""The reports: when one can be made, making it, and the files made before (WO-21, 28, 29).

A 초안 year can always be reported, marked 초안. In any other year a report is for submission, so it needs the same
settled 소명 and 공시 대조 as a 마감 (``closing.check_of``) and no 확정 불가 지표. What is on the indicator screens comes from
the confirmed uploads only, so there is nothing to check about unconfirmed ones: a missing upload shows as 확정 불가.
The 정성 parts of the 신규인증 never block it: a report made before they are all 완료 or 해당없음 is 정성 미완 (WO-33, 6).
"""

from __future__ import annotations

import hashlib

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from api.services import closing, qualitative, report_hwpx, years
from api.services.ieqas_recalc import compute, load_ruleset
from ieqas.pipeline import Calculation
from ieqas.reports.content import TRACKS, Report, ReportData, file_name
from models import ReportFile, Tenant, User, YearClosing

BLOCKING = ("roster", "claim_reason", "claim_evidence", "disclosure_reason", "undetermined")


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


def _inputs(tenant: Tenant, track: str) -> dict[str, str]:
    """제정(규정제출) of the 신규인증 and the 실태조사 is the 규정 내용 of 종합 판정, the only place it is typed (WO-33, 7-1)."""
    return {"video30_rule": tenant.video30_rule_text or ""} if track in ("new", "survey") else {}


async def closing_of(session: AsyncSession, tenant: Tenant) -> YearClosing | None:
    """The 마감 the year is closed with now."""
    return await session.scalar(select(YearClosing).where(
        YearClosing.tenant_id == tenant.id, YearClosing.eval_year == tenant.eval_year,
        YearClosing.reopened_at.is_(None)))


def _file(f: ReportFile, by: str | None, closed: YearClosing | None) -> dict:
    """``submission``: 제출용, a file with the values the year is closed with, on the track it was closed for."""
    return {"id": str(f.id), "file_name": f.file_name, "track": f.track, "year": f.eval_year, "draft": f.is_draft,
            "unfinished": f.unfinished,
            "with_cover": f.with_cover, "rule_year": f.rule_year, "size_bytes": f.size_bytes,
            "created_at": f.created_at, "created_by": by,
            "submission": (closed is not None and not f.is_draft and not f.unfinished and f.closing_id == closed.id
                           and f.track == closed.summary["track"])}


async def overview(session: AsyncSession, tenant: Tenant, track: str) -> dict:
    """The 보고서 생성 card of a track, for the 평가연도 being worked on."""
    check_track(track)
    closed = await closing_of(session, tenant)
    files = (await session.execute(
        select(ReportFile, User.name).outerjoin(User, User.id == ReportFile.created_by)
        .where(ReportFile.tenant_id == tenant.id, ReportFile.track == track)
        .order_by(ReportFile.created_at.desc(), ReportFile.id))).all()
    return {"track": track, "year": tenant.eval_year, "draft": years.on_draft(session), "closed": closed is not None,
            "blocks": await open_items(session, tenant, await compute(session, tenant, track)),
            "inputs": _inputs(tenant, track), "files": [_file(f, by, closed) for f, by in files]}


async def make(session: AsyncSession, tenant: Tenant, track: str, with_cover: bool, user: User) -> dict:
    """Make the report from the values of now, and keep it."""
    check_track(track)
    calc = await compute(session, tenant, track)
    await ensure_settled(session, tenant, calc, "보고서를 만들")
    rules = await load_ruleset(session, tenant, track)
    try:
        texts = await qualitative.for_report(session, tenant) if track == "new" else {}
    except qualitative.QualitativeError as exc:
        raise ReportError(str(exc)) from exc
    data = ReportData(track=track, year=tenant.eval_year, school=tenant.name, campus=tenant.campus, rules=rules,
                      outcomes=calc.outcomes, inputs=_inputs(tenant, track),
                      draft=years.on_draft(session), cover=with_cover, **texts)
    name = file_name(data)
    content = await run_in_threadpool(report_hwpx.write, Report(data), name.removesuffix(".hwpx"))
    closed = await closing_of(session, tenant)
    f = ReportFile(tenant_id=tenant.id, eval_year=tenant.eval_year, track=track, is_draft=data.draft,
                   with_cover=with_cover, unfinished=data.unfinished, closing_id=closed.id if closed else None, rule_year=rules.year,
                   file_name=name, content=content, size_bytes=len(content),
                   sha256=hashlib.sha256(content).hexdigest(), created_by=user.id)
    session.add(f)
    await session.flush()
    await session.refresh(f, ["created_at"])
    return _file(f, user.name, closed)
