"""Helpers shared by the indicator calculations."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from ieqas.calc.types import IndicatorValue, StudentIn
from ieqas.core.terms import term_start
from ieqas.domain import EnrollmentStatus, Judgment, ResultStatus
from ieqas.rules.engine import Rule, RuleSet


def judge(rule: Rule, value: Decimal | None) -> str:
    """Judge a rounded value against a rule. A value that cannot be computed counts against the school
    (default 12: 산출 불가 → 미충족 / 부실)."""
    if rule.outcome == "poor":
        if value is None:
            return Judgment.POOR
        return Judgment.POOR if rule.holds(value) else Judgment.NOT_POOR
    if value is None:
        return Judgment.NOT_MET
    return Judgment.MET if rule.holds(value) else Judgment.NOT_MET


def apply_rule(value: IndicatorValue, rule: Rule, x: Decimal | int | None = None) -> None:
    """Judge ``x`` (default: the ratio) and record the margin and unit shown next to the judgment."""
    x = value.ratio if x is None else x
    value.judgment = judge(rule, x)
    value.margin, value.unit = rule.margin(x), rule.unit


def missing_value(indicator: str, stage: str, message: str, threshold: str | None = None) -> IndicatorValue:
    """The source upload or input is absent: no value and no judgment, so the verdict waits for it."""
    return IndicatorValue(indicator, stage, ResultStatus.MISSING_INPUT, threshold=threshold, warnings=[message])


def is_good(judgment: str | None) -> bool:
    return judgment in (Judgment.MET, Judgment.NOT_POOR)


def levels(rules: RuleSet, indicator: str, variant: str = "") -> frozenset[str]:
    return frozenset(rules.items(indicator, variant=variant))


def admitted_on_or_before(student: StudentIn, day: date) -> bool:
    start = student.admission_date or term_start(student.admission_term)
    return start is None or start <= day


def status_on(student: StudentIn, day: date) -> str | None:
    """학적 on a past day, from the current status and its change date (one transition is tracked).

    Current 재학 with a change after ``day`` (복학) means the student was on leave that day.
    Any other current status with a change after ``day`` means the student was still 재학 that day.
    """
    if not admitted_on_or_before(student, day):
        return None
    status, changed = student.enrollment_status, student.status_changed_on
    if status == EnrollmentStatus.ENROLLED:
        return EnrollmentStatus.LEAVE if changed is not None and changed > day else EnrollmentStatus.ENROLLED
    if changed is not None and changed > day:
        return EnrollmentStatus.ENROLLED
    return status


def enrolled_on(student: StudentIn, day: date) -> bool:
    """재학 on ``day`` (휴학 excluded)."""
    return status_on(student, day) == EnrollmentStatus.ENROLLED


def registered_on(student: StudentIn, day: date) -> bool:
    """재적 on ``day``: 재학 or 휴학 (중도탈락률 모수)."""
    return status_on(student, day) in (EnrollmentStatus.ENROLLED, EnrollmentStatus.LEAVE)


EVIDENCE_REQUIRED_YES = "Y"
NOTE_NEEDS_EVIDENCE = "증빙 필요: 제출 전 소명 증빙을 첨부하세요"
NOTE_NO_EVIDENCE_SKIPPED = "증빙이 없어 반영하지 않음 (증빙 필수 설정)"


def evidence_required(rules: RuleSet) -> bool:
    """Whether a 소명 counts only once it has evidence (rule CLAIM_EVIDENCE_REQUIRED, default N)."""
    return rules.has("CLAIM_EVIDENCE_REQUIRED") and rules.text("CLAIM_EVIDENCE_REQUIRED") == EVIDENCE_REQUIRED_YES


def claims_summary(total: int, counted: int, no_evidence: int) -> dict:
    """Kept in the 소명 후 detail of every indicator that takes 소명; the verdict adds up ``pending``."""
    return {"total": total, "counted": counted, "no_evidence": no_evidence, "pending": no_evidence}
