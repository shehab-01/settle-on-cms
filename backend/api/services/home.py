"""Home dashboard aggregate: today's todo counts, the 다음 조치 list and the 업무 타임라인.

The 0–100 인증 준비도 score and its /20 bars were removed by WO v2.3 (scores are replaced by 충족 / 미충족 and
여유폭); the home verdict, tiers and indicator values now come from the v2.3 track verdict (GET /ieqas/verdict).
The todo counts still read the stored indicator results through certification_summary.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.services.summary import certification_summary
from models.domain import LawEducationSession, VisaChangeRequest, VisaRecord
from models.operations import ComplianceMilestone, EvidenceItem, SupplementRequest, TenantEvent

VISA_EXPIRE_SOON_DAYS = 30


def _shortfall(ind: dict | None) -> int | None:
    """denominator − numerator (people still missing the bar), None without data."""
    if ind is None or ind.get("numerator") is None or ind.get("denominator") is None:
        return None
    return max(0, int(ind["denominator"]) - int(ind["numerator"]))


async def _todo_counts(
    session: AsyncSession, *, tenant_id, summary: dict
) -> dict:
    today = date.today()
    visa_soon = int(
        await session.scalar(
            select(func.count())
            .select_from(VisaRecord)
            .where(
                and_(
                    VisaRecord.tenant_id == tenant_id,
                    VisaRecord.expiry_date >= today,
                    VisaRecord.expiry_date <= today + timedelta(days=VISA_EXPIRE_SOON_DAYS),
                )
            )
        )
        or 0
    )
    docs_missing = int(
        await session.scalar(
            select(func.count())
            .select_from(EvidenceItem)
            .where(
                EvidenceItem.tenant_id == tenant_id,
                EvidenceItem.status == "MISSING",
            )
        )
        or 0
    )

    lang = summary["core"]["language"]
    lang_short_new = _shortfall(lang["new"])
    lang_short_enr = _shortfall(lang["enrolled"])
    lang_short = (
        None
        if lang_short_new is None and lang_short_enr is None
        else (lang_short_new or 0) + (lang_short_enr or 0)
    )

    return {
        "visa": visa_soon,
        "lang": lang_short,
        "lawedu": _shortfall(summary["core"]["law_education"]),
        "docs": docs_missing,
    }


def _next_actions(todos: dict) -> list[dict]:
    actions = []
    if todos["lang"]:
        actions.append(
            {
                "label": f"TOPIK 미충족 {todos['lang']}명 개선 필요",
                "cta": "대상자 조회",
                "href": "/dashboard/language/list",
            }
        )
    if todos["lawedu"]:
        actions.append(
            {
                "label": f"법령교육 미이수 {todos['lawedu']}명 조치 필요",
                "cta": "명단 보기",
                "href": "/dashboard/law-education/list",
            }
        )
    if todos["visa"]:
        actions.append(
            {
                "label": f"체류만료 예정자 {todos['visa']}명 확인 필요",
                "cta": "명단 보기",
                "href": "/dashboard/illegal-stay/risk",
            }
        )
    if todos["docs"]:
        actions.append(
            {
                "label": f"교육부 제출자료 {todos['docs']}건 미작성",
                "cta": "제출자료 보기",
                "href": "/dashboard/history/docs",
            }
        )
    return actions


# ── 업무 타임라인 (rolling window, 3 layers) ──────────────────────────────────
#   derived    — dates already in the domain tables (law sessions, appointments,
#                visa changes, 보완요청 deadlines, expiry clusters)
#   compliance — GLOBAL annual IEQAS cycle rows (compliance_milestones, seeded)
#   custom     — user-entered tenant_events ('일정 추가')

TIMELINE_DEFAULT_DAYS = 30
TIMELINE_MAX_ITEMS = 20

# The seeded IEQAS milestones are hidden for now — the MOE-공고-dependent dates
# (e.g. 7/31 모니터링 제출) aren't confirmed yet. Flip to True (and verify the
# dates in seeds/compliance_milestones.py) to bring the compliance layer back.
SHOW_COMPLIANCE_MILESTONES = False


def _milestone_date(m: ComplianceMilestone, start: date, end: date) -> date | None:
    """Concrete date for an annual month/day within [start, end] (handles the
    year boundary), else None."""
    for year in (start.year, start.year + 1):
        try:
            d = date(year, m.month, m.day)
        except ValueError:  # e.g. 2/29 on a non-leap year
            continue
        if start <= d <= end:
            return d
    return None


async def collect_timeline(
    session: AsyncSession,
    *,
    tenant_id,
    start: date,
    end: date,
    include_done: bool = True,
) -> list[dict]:
    """The 3-layer merge over an arbitrary [start, end] window. Custom (user
    to-do) items carry id/done/note; derived + compliance items are read-only.
    Used by both the home card (rolling window, done hidden) and the calendar
    board (month range, done shown)."""
    items: list[dict] = []

    def add(
        d: date,
        label: str,
        type_: str,
        href: str | None,
        id_: str | None = None,
        done: bool = False,
        note: str | None = None,
    ):
        items.append(
            {
                "id": id_,
                "date": d.isoformat(),
                "label": label,
                "type": type_,
                "href": href,
                "done": done,
                "note": note,
            }
        )

    # custom — user to-dos
    ev_stmt = select(TenantEvent).where(
        TenantEvent.tenant_id == tenant_id,
        TenantEvent.event_date >= start,
        TenantEvent.event_date <= end,
    )
    if not include_done:
        ev_stmt = ev_stmt.where(TenantEvent.done.is_(False))
    events = (await session.execute(ev_stmt)).scalars().all()
    for e in events:
        add(e.event_date, e.title, "custom", e.href, str(e.id), e.done, e.note)

    # compliance — annual cycle rows (latest effective_year wins per label)
    if SHOW_COMPLIANCE_MILESTONES:
        milestones = (
            await session.execute(
                select(ComplianceMilestone).order_by(ComplianceMilestone.effective_year)
            )
        ).scalars().all()
        latest: dict[tuple[int, int, str], ComplianceMilestone] = {
            (m.month, m.day, m.label): m for m in milestones
        }
        for m in latest.values():
            d = _milestone_date(m, start, end)
            if d is not None:
                add(d, m.label, "compliance", m.href)

    # derived — upcoming 법령교육 차수
    sessions = (
        await session.execute(
            select(LawEducationSession).where(
                LawEducationSession.tenant_id == tenant_id,
                LawEducationSession.education_date >= start,
                LawEducationSession.education_date <= end,
            )
        )
    ).scalars().all()
    for s in sessions:
        label = f"법령교육 {s.session_no}차 시행"
        if s.topic:
            label += f" · {s.topic}"
        add(s.education_date, label, "derived", "/dashboard/law-education/list")

    # derived — 출입국 방문예약 (grouped per day)
    appt_rows = (
        await session.execute(
            select(VisaRecord.appointment_at, func.count())
            .where(
                VisaRecord.tenant_id == tenant_id,
                VisaRecord.appointment_at >= start,
                VisaRecord.appointment_at <= end,
            )
            .group_by(VisaRecord.appointment_at)
        )
    ).all()
    for d, n in appt_rows:
        add(d, f"출입국 방문예약 {n}건", "derived", "/dashboard/visa/appointment")

    # derived — 비자변경 예정 (open requests, grouped per day)
    change_rows = (
        await session.execute(
            select(VisaChangeRequest.planned_date, func.count())
            .where(
                VisaChangeRequest.tenant_id == tenant_id,
                VisaChangeRequest.planned_date >= start,
                VisaChangeRequest.planned_date <= end,
                VisaChangeRequest.status.in_(["PREPARING", "SUBMITTED"]),
            )
            .group_by(VisaChangeRequest.planned_date)
        )
    ).all()
    for d, n in change_rows:
        add(d, f"비자변경 예정 {n}건", "derived", "/dashboard/visa/change")

    # derived — 교육부 보완요청 마감 (unresolved)
    supplements = (
        await session.execute(
            select(SupplementRequest).where(
                SupplementRequest.tenant_id == tenant_id,
                SupplementRequest.deadline >= start,
                SupplementRequest.deadline <= end,
                SupplementRequest.status != "DONE",
            )
        )
    ).scalars().all()
    for r in supplements:
        content = r.content if len(r.content) <= 24 else r.content[:24] + "…"
        add(r.deadline, f"보완요청 마감 · {content}", "derived", "/dashboard/history/request")

    # derived — 체류만료 (grouped per day)
    expiry_rows = (
        await session.execute(
            select(VisaRecord.expiry_date, func.count())
            .where(
                VisaRecord.tenant_id == tenant_id,
                VisaRecord.expiry_date >= start,
                VisaRecord.expiry_date <= end,
            )
            .group_by(VisaRecord.expiry_date)
        )
    ).all()
    for d, n in expiry_rows:
        add(d, f"체류만료 {n}명", "derived", "/dashboard/visa/expire")

    # custom to-dos first within a day (actionable), then compliance, then derived
    type_rank = {"custom": 0, "compliance": 1, "derived": 2}
    items.sort(key=lambda x: (x["date"], type_rank.get(x["type"], 9)))
    return items


async def home_timeline(
    session: AsyncSession, *, tenant_id, days: int = TIMELINE_DEFAULT_DAYS
) -> list[dict]:
    """Rolling forward window for the home card — open to-dos only, capped."""
    start = date.today()
    items = await collect_timeline(
        session,
        tenant_id=tenant_id,
        start=start,
        end=start + timedelta(days=days),
        include_done=False,
    )
    return items[:TIMELINE_MAX_ITEMS]


async def home_calendar(
    session: AsyncSession, *, tenant_id, start: date, end: date
) -> list[dict]:
    """Full month(s) range for the /calendar board — includes completed to-dos."""
    return await collect_timeline(
        session, tenant_id=tenant_id, start=start, end=end, include_done=True
    )


async def home_summary(
    session: AsyncSession, *, tenant_id, eval_year: int
) -> dict:
    summary = await certification_summary(
        session, tenant_id=tenant_id, eval_year=eval_year
    )
    todos = await _todo_counts(session, tenant_id=tenant_id, summary=summary)
    return {
        "eval_year": summary["eval_year"],
        "next_actions": _next_actions(todos),
        "todos": todos,
    }