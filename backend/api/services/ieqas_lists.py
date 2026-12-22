"""Per-student lists for the 명단·알림 screens, taken from the v2.3 calculation (decision #126).

The indicator pages show counts; these screens list the students behind them. Each list comes from the
same calculation the indicator pages use, so a list and its indicator cannot disagree:

- 탈락 학생: the dropout roster recount (자퇴·제적 in the window), with each student's C-1 소명.
- 언어 미충족: 언어 신입·재학 rows in the 소명 후 population that do not count.
- 법령 미이수: the 법령 population minus the students counted 소명 후, with why a participation did not count.
- 장학금 과다수혜: form (6) rows counted 소명 후 whose 실부담률 is under the given percent.
- 국적별 교차표 rates, and the counts the 알림 screens offer as targets.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.services.ieqas_recalc import context_for, load_data, load_ruleset
from ieqas.calc.common import levels, registered_on
from ieqas.calc.dropout import DropoutClaimRow, dropped_in_window
from ieqas.calc.language import LangStudentRow
from ieqas.calc.tuition import TuitionRow
from ieqas.calc.types import CalcContext, StudentIn
from ieqas.domain import Indicator
from ieqas.pipeline import Calculation, TenantData, calculate
from ieqas.rules.engine import RuleNotFound
from models.domain import AttendanceRecord, IllegalStayConfirmation, Student, VisaRecord
from models.foundation import Tenant

CURRENT = ("ENROLLED", "LEAVE")  # 재적 (CMS academic_status)
ATT_WATCH, ATT_MID, ATT_HIGH = 85, 75, 60  # attendance % bands of the 위험 예측 명단


@dataclass
class Snapshot:
    data: TenantData
    ctx: CalcContext
    calc: Calculation


async def snapshot(session: AsyncSession, tenant: Tenant) -> Snapshot:
    rules = await load_ruleset(session, tenant)
    data = await load_data(session, tenant, rules)
    ctx = context_for(tenant, rules)
    return Snapshot(data, ctx, calculate(data, ctx))


# ───────────── 중도탈락 ─────────────


@dataclass
class DroppedStudent:
    student: StudentIn
    claim: DropoutClaimRow | None


def dropout_roster(snap: Snapshot) -> tuple[list[StudentIn], list[StudentIn]]:
    """(재적 on the basis date, 자퇴·제적 in the window) of the dropout population; empty without the rules."""
    rules = snap.ctx.rules
    try:
        basis = rules.date("DROPOUT_PERIOD", param="basis_date")
        start = rules.date("DROPOUT_PERIOD", param="window_start")
        end = rules.date("DROPOUT_PERIOD", param="window_end")
        allowed = levels(rules, "DROPOUT_POPULATION")
    except RuleNotFound:
        return [], []
    pool = [s for s in snap.data.students.values() if s.program_level in allowed]
    return ([s for s in pool if registered_on(s, basis)],
            [s for s in pool if dropped_in_window(s, start, end)])


def dropped_students(snap: Snapshot) -> list[DroppedStudent]:
    outcome = snap.calc.outcomes.get(Indicator.DROPOUT)
    claims = {r.student_no: r for r in (outcome.rows if outcome is not None else [])}
    _, dropped = dropout_roster(snap)
    out = [DroppedStudent(s, claims.get(s.student_no)) for s in dropped]
    return sorted(out, key=lambda d: (d.student.status_changed_on or date.min, d.student.student_no), reverse=True)


# ───────────── 언어 ─────────────


def lang_unmet(snap: Snapshot) -> list[tuple[str, LangStudentRow]]:
    """("new" | "enrolled", row) for each 언어 row in the 소명 후 population that does not count."""
    out = []
    for key, indicator in (("new", Indicator.LANG_NEW), ("enrolled", Indicator.LANG_ENROLLED)):
        outcome = snap.calc.outcomes.get(indicator)
        if outcome is None or outcome.after.denominator is None:
            continue
        out += [(key, r) for r in outcome.rows if r.in_after and not r.counted_after]
    return out


def has_score_below(row: LangStudentRow) -> bool:
    """The student sat a test that is below the standard (vs. no usable score at all)."""
    return any(n.endswith("미달") and ":" in n and not n.startswith("코드") for n in row.notes)


# ───────────── 법령 ─────────────


def law_unfinished(snap: Snapshot) -> list[tuple[str, list[str]]]:
    """(student_no, reasons) for the 법령 population not counted 소명 후; reasons say why a participation
    did not count (empty when the student has no participation)."""
    outcome = snap.calc.outcomes.get(Indicator.LAW_EDU)
    if outcome is None:
        return []
    counted = {a.student_no for a in outcome.attendance if a.counted_after}
    reasons: dict[str, list[str]] = {}
    for a in outcome.attendance:
        for r in a.reasons:
            if not r.startswith("중복") and r not in reasons.setdefault(a.student_no, []):
                reasons[a.student_no].append(r)
    return [(no, reasons.get(no, [])) for no in sorted(outcome.population) if no not in counted]


# ───────────── 등록금 ─────────────


def burden_pct(row: TuitionRow) -> Decimal | None:
    if not row.billed_amount:
        return None
    return Decimal(row.billed_amount - row.counted_scholarship) / Decimal(row.billed_amount) * 100


def tuition_overaid(snap: Snapshot, below: int) -> list[tuple[TuitionRow, Decimal]]:
    """Form (6) rows counted 소명 후 whose 실부담률 (고지액 − 반영 장학금) ÷ 고지액 is under ``below`` %."""
    outcome = snap.calc.outcomes.get(Indicator.TUITION)
    out = []
    for r in (outcome.rows if outcome is not None else []):
        pct = burden_pct(r)
        if r.included_after and pct is not None and pct < below:
            out.append((r, pct))
    return sorted(out, key=lambda x: (x[1], x[0].student_no, x[0].semester))


# ───────────── counts that are not indicator-based ─────────────


def attendance_band(rate: float) -> tuple[str, str] | None:
    if rate < ATT_HIGH:
        return "고위험", "red"
    if rate < ATT_MID:
        return "중위험", "orange"
    if rate < ATT_WATCH:
        return "관찰필요", "amber"
    return None


async def attendance_risk_counts(session: AsyncSession, tenant_id) -> dict[str, int]:
    """재학 students by attendance band; 정상 = 재학 students not in a band (with or without a record)."""
    enrolled = await session.scalar(select(func.count()).select_from(Student).where(
        Student.tenant_id == tenant_id, Student.academic_status == "ENROLLED")) or 0
    rates = (await session.execute(
        select(AttendanceRecord.attendance_rate).join(Student, (Student.tenant_id == AttendanceRecord.tenant_id)
                                                      & (Student.student_no == AttendanceRecord.student_no))
        .where(AttendanceRecord.tenant_id == tenant_id, Student.academic_status == "ENROLLED",
               AttendanceRecord.attendance_rate.is_not(None))
    )).scalars().all()
    counts = {"고위험": 0, "중위험": 0, "관찰필요": 0}
    for rate in rates:
        band = attendance_band(float(rate))
        if band is not None:
            counts[band[0]] += 1
    return {"high": counts["고위험"], "mid": counts["중위험"], "watch": counts["관찰필요"],
            "normal": enrolled - sum(counts.values())}


def visa_band(dday: int) -> str | None:
    if dday < 0:
        return "expired"
    if dday <= 30:
        return "d30"
    if dday <= 60:
        return "d60"
    if dday <= 90:
        return "d90"
    return None


async def visa_counts(session: AsyncSession, tenant_id) -> dict[str, int]:
    """Visa records of 재적 students by days to expiry: 기간 경과, ≤30, 31~60, 61~90 (each student once)."""
    today = date.today()
    expiries = (await session.execute(
        select(VisaRecord.expiry_date).join(Student, (Student.tenant_id == VisaRecord.tenant_id)
                                            & (Student.student_no == VisaRecord.student_no))
        .where(VisaRecord.tenant_id == tenant_id, Student.academic_status.in_(CURRENT),
               VisaRecord.expiry_date <= today + timedelta(days=90))
    )).scalars().all()
    counts = {"expired": 0, "d30": 0, "d60": 0, "d90": 0}
    for expiry in expiries:
        band = visa_band((expiry - today).days)
        if band is not None:
            counts[band] += 1
    return counts


async def illegal_count(session: AsyncSession, tenant_id) -> int:
    return await session.scalar(select(func.count(func.distinct(IllegalStayConfirmation.student_no))).where(
        IllegalStayConfirmation.tenant_id == tenant_id, IllegalStayConfirmation.confirmed.is_(True))) or 0


async def current_by_nation(session: AsyncSession, tenant_id) -> list[tuple[str, int]]:
    rows = (await session.execute(
        select(Student.nationality, func.count()).where(Student.tenant_id == tenant_id,
                                                        Student.academic_status.in_(CURRENT))
        .group_by(Student.nationality)
    )).all()
    return sorted(((n or "미지정", int(c)) for n, c in rows), key=lambda x: (-x[1], x[0]))
