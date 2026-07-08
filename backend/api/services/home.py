"""Home dashboard aggregate — readiness score + today's todo counts.

Readiness score (인증 준비도): each of the 5 quantitative indicators maps to a
0–20 bar from its *margin* vs. the MOE threshold the rule engine already
resolved (stored on indicator_results via threshold_id — no thresholds are
hardcoded here). The 5 bars sum to a 0–100 gauge.

Scale (matches the 4-tier risk colors):
  passed:  13 + 7 × clamp(h / 0.25, 0, 1)   → 13 at the line, 20 at ≥25% headroom
  failed:  12 × clamp(1 + h / 0.5, 0, 1)    → 12 just under, 0 at ≥50% breach
  where h = signed margin ratio (positive = good side), direction from the
  threshold row's comparator (LT/LTE = lower-is-better, GT/GTE = higher-is-better).
  Any pass ≥ 13 and any fail ≤ 12 — a failing indicator can never outscore a
  passing one.

Special cases:
  * COUNT bands (small-school headcount tiers): under limit → 20, at limit → 16,
    over → the fail curve. Margin math on a 1–3명 threshold is meaningless.
  * ILLEGAL_STAY at INVESTIGATION_RISK (실태조사 대상) → bar forced ≤ 3.
  * LANGUAGE = min(신입, 재학) — both must pass simultaneously (편람).
  * Mandatory gate: if the *reconciled* mandatory verdict fails (i.e. after the
    편람 완화 기준 in certification_summary), the total is capped at 59 — the
    gauge can never read healthy while certification is impossible.
  * Missing indicators score None ("데이터 없음") and the total shows as null
    until all 5 have results — no fake red alarms on an empty tenant.

The headline label comes from the real certification verdict, never from the
point total.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.services.summary import certification_summary
from models.domain import LawEducationSession, VisaChangeRequest, VisaRecord
from models.operations import ComplianceMilestone, EvidenceItem, SupplementRequest, TenantEvent

# Scoring constants (display rubric only — pass/fail itself stays rule-engine data).
BAR_MAX = Decimal(20)
PASS_FLOOR = Decimal(13)          # any pass scores at least this
PASS_SPAN = Decimal(7)            # 13 → 20 across the headroom band
PASS_FULL_MARGIN = Decimal("0.25")  # ≥25% headroom = full bar
FAIL_CEIL = Decimal(12)           # any fail scores at most this
FAIL_ZERO_MARGIN = Decimal("0.5")   # ≥50% breach = 0
COUNT_PASS_ROOM = Decimal(20)     # COUNT tier: under the limit
COUNT_PASS_AT_LIMIT = Decimal(16)  # COUNT tier: exactly at the limit
INVESTIGATION_CAP = Decimal(3)    # 실태조사 대상 → bar forced down
MANDATORY_FAIL_TOTAL_CAP = 59     # failed mandatory → total capped in 위험 range

VISA_EXPIRE_SOON_DAYS = 30

BAR_ORDER = [
    ("ILLEGAL_STAY", "불법체류율"),
    ("DROPOUT_RATE", "중도탈락률"),
    ("TUITION_BURDEN", "등록금부담률"),
    ("KOREAN_LAW_EDU", "법령이수율"),
    ("LANGUAGE", "언어능력"),
]


def _clamp01(x: Decimal) -> Decimal:
    return max(Decimal(0), min(Decimal(1), x))


def _margin(value: Decimal, comparator: str, threshold: Decimal) -> Decimal:
    """Signed margin ratio; positive = on the good side of the line."""
    if threshold == 0:
        # Degenerate row; only the sign of the value is meaningful.
        return Decimal(0) if value == 0 else Decimal(-1)
    if comparator in ("LT", "LTE"):
        return (threshold - value) / threshold
    return (value - threshold) / threshold


def _indicator_score(ind: dict | None) -> Decimal | None:
    """One indicator dict (as built by certification_summary) → 0–20 or None."""
    if ind is None or ind.get("value") is None or ind.get("threshold_value") is None:
        return None
    value = Decimal(str(ind["value"]))
    threshold = Decimal(str(ind["threshold_value"]))
    passed = bool(ind.get("passed"))

    if ind.get("judge_type") == "COUNT":
        if passed:
            score = COUNT_PASS_ROOM if value < threshold else COUNT_PASS_AT_LIMIT
        else:
            h = _margin(value, "LTE", threshold if threshold > 0 else Decimal(1))
            score = FAIL_CEIL * _clamp01(Decimal(1) + h / FAIL_ZERO_MARGIN)
    else:
        h = _margin(value, ind.get("comparator") or "GTE", threshold)
        if passed:
            score = PASS_FLOOR + PASS_SPAN * _clamp01(h / PASS_FULL_MARGIN)
        else:
            score = FAIL_CEIL * _clamp01(Decimal(1) + h / FAIL_ZERO_MARGIN)

    if ind.get("risk_status") == "INVESTIGATION_RISK":
        score = min(score, INVESTIGATION_CAP)
    return score


def _round_int(d: Decimal) -> int:
    return int(d.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _shortfall(ind: dict | None) -> int | None:
    """denominator − numerator (people still missing the bar), None without data."""
    if ind is None or ind.get("numerator") is None or ind.get("denominator") is None:
        return None
    return max(0, int(ind["denominator"]) - int(ind["numerator"]))


def _bars(summary: dict) -> list[dict]:
    core = summary["core"]
    lang = core["language"]
    per_code: dict[str, tuple[Decimal | None, str | None]] = {}

    for code, ind in (
        ("ILLEGAL_STAY", summary["mandatory"]["illegal_stay"]),
        ("DROPOUT_RATE", core["dropout"]),
        ("TUITION_BURDEN", core["tuition"]),
        ("KOREAN_LAW_EDU", core["law_education"]),
    ):
        per_code[code] = (_indicator_score(ind), ind.get("value_label") if ind else None)

    # LANGUAGE: both sub-rates must pass → the bar is the weaker of the two.
    s_new = _indicator_score(lang["new"])
    s_enr = _indicator_score(lang["enrolled"])
    if s_new is None or s_enr is None:
        per_code["LANGUAGE"] = (None, None)
    else:
        label_parts = []
        if lang["new"]:
            label_parts.append(f"신입 {lang['new']['value_label']}")
        if lang["enrolled"]:
            label_parts.append(f"재학 {lang['enrolled']['value_label']}")
        per_code["LANGUAGE"] = (min(s_new, s_enr), " · ".join(label_parts) or None)

    passed_by_code = {
        "ILLEGAL_STAY": bool(
            summary["mandatory"]["illegal_stay"]
            and summary["mandatory"]["illegal_stay"]["passed"]
        ),
        "DROPOUT_RATE": core["passed_flags"]["dropout"],
        "TUITION_BURDEN": core["passed_flags"]["tuition"],
        "KOREAN_LAW_EDU": core["passed_flags"]["law_education"],
        "LANGUAGE": core["passed_flags"]["language"],
    }

    bars = []
    for code, name in BAR_ORDER:
        score, value_label = per_code[code]
        has_data = score is not None
        rounded = _round_int(score) if has_data else None
        bars.append(
            {
                "key": code,
                "name": name,
                "score": rounded,
                "max": int(BAR_MAX),
                "pct": round(rounded / int(BAR_MAX) * 100) if has_data else 0,
                "value_label": value_label,
                "passed": passed_by_code[code] if has_data else None,
                "has_data": has_data,
            }
        )
    return bars


def _headline(
    summary: dict, bars: list[dict], score: int | None
) -> tuple[str, str]:
    """(status_tier, status_label) from the real verdict — never from the score."""
    data_count = sum(1 for b in bars if b["has_data"])
    if data_count < len(bars):
        return "watch", f"데이터 입력 중 · {data_count}/5 지표 산출됨"

    illegal = summary["mandatory"]["illegal_stay"]
    investigation = bool(illegal and illegal.get("risk_status") == "INVESTIGATION_RISK")
    mandatory_passed = summary["mandatory"]["passed"]
    certified = summary["certified"]
    all_pass = all(b["passed"] for b in bars)

    if investigation:
        return "risk", "인증 유지 가능성 : 매우 낮음 — 실태조사 위험, 즉시 조치 필요"
    if not mandatory_passed:
        return "risk", "인증 유지 가능성 : 매우 낮음 — 필수지표(불법체류율) 미달"
    if not certified:
        return "warning", "인증 유지 가능성 : 낮음 — 핵심지표 보완 필요"
    if all_pass:
        return "stable", "인증 유지 가능성 : 매우 높음"
    return "watch", "인증 유지 가능성 : 높음"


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

    bars = _bars(summary)
    data_complete = all(b["has_data"] for b in bars)

    score: int | None = None
    capped = False
    if data_complete:
        score = sum(b["score"] for b in bars)
        if not summary["mandatory"]["passed"] and score > MANDATORY_FAIL_TOTAL_CAP:
            score = MANDATORY_FAIL_TOTAL_CAP
            capped = True

    status, status_label = _headline(summary, bars, score)
    todos = await _todo_counts(session, tenant_id=tenant_id, summary=summary)

    return {
        "eval_year": summary["eval_year"],
        "certified": summary["certified"],
        "score": score,
        "capped": capped,
        "status": status,
        "status_label": status_label,
        "data_complete": data_complete,
        "data_count": sum(1 for b in bars if b["has_data"]),
        "bars": bars,
        "next_actions": _next_actions(todos),
        "todos": todos,
    }
