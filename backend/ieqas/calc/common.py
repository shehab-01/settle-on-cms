"""Helpers shared by the indicator calculations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from ieqas.calc.types import IndicatorValue, StudentIn
from ieqas.core.terms import term_start
from ieqas.core.texts import quoted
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


def came_back_after(student: StudentIn, day: date) -> bool:
    """Read as on leave on ``day`` only because a student now 재학 has a later 학적변동일. Only the latest change is
    kept, so the student may have been 재학 that day and left after it."""
    return student.enrollment_status == EnrollmentStatus.ENROLLED and status_on(student, day) == EnrollmentStatus.LEAVE


def came_back_note(student_nos, when: str, effect: str) -> str:
    return (f"재학생 {len(student_nos)}명은 학적변동일(복학일)이 {when} 뒤여서 그때 휴학으로 보고 {effect}. "
            f"그때 재학이었다면 학적변동일을 확인하세요: 학번 {quoted(student_nos)}")


def enrolled_on(student: StudentIn, day: date) -> bool:
    """재학 on ``day`` (휴학 excluded)."""
    return status_on(student, day) == EnrollmentStatus.ENROLLED


def registered_on(student: StudentIn, day: date) -> bool:
    """재적 on ``day``: 재학 or 휴학 (중도탈락률 모수)."""
    return status_on(student, day) in (EnrollmentStatus.ENROLLED, EnrollmentStatus.LEAVE)


EVIDENCE_ALL, EVIDENCE_NONE = "all", "none"  # CLAIM_EVIDENCE_REQUIRED, or the 소명 유형 numbers that need 증빙
EVIDENCE_SKIP = "skip"  # CLAIM_WITHOUT_EVIDENCE: "count" (default) or this
NOTE_NEEDS_EVIDENCE = "증빙 필요: 제출 전 소명 증빙을 첨부하세요"
NOTE_NO_EVIDENCE_SKIPPED = "증빙 필요: 증빙이 없어 반영하지 않음 (설정)"


@dataclass(frozen=True)
class EvidenceRule:
    """What an indicator's 소명 need (WO-R1): a 소명 whose 유형 needs 증빙 and has none is marked "증빙 필요". It still
    counts in 소명 후, unless the school setting skips it."""

    types: frozenset[int] | None  # 소명 유형 (code / 사유) that need 증빙; None = every one
    skip: bool

    def missing(self, claim_type: int | None, has_evidence: bool) -> bool:
        """A 소명 without a 사유 yet may turn out to need 증빙, so only the "none" setting frees it."""
        if has_evidence or (self.types is not None and not self.types):
            return False
        return self.types is None or claim_type is None or claim_type in self.types

    def blocks(self, claim_type: int | None, has_evidence: bool) -> bool:
        return self.skip and self.missing(claim_type, has_evidence)


def evidence_rule(rules: RuleSet, indicator: str) -> EvidenceRule:
    types = None
    if rules.has("CLAIM_EVIDENCE_REQUIRED", variant=indicator):
        items = rules.items("CLAIM_EVIDENCE_REQUIRED", variant=indicator)
        if items != [EVIDENCE_ALL]:
            types = frozenset(int(i) for i in items if i != EVIDENCE_NONE)
    skip = rules.has("CLAIM_WITHOUT_EVIDENCE") and rules.text("CLAIM_WITHOUT_EVIDENCE") == EVIDENCE_SKIP
    return EvidenceRule(types, skip)


def claims_summary(total: int, counted: int, no_evidence: int) -> dict:
    """Kept in the 소명 후 detail of every indicator that takes 소명; the verdict adds up ``pending``. ``no_evidence``:
    소명 that count, or would, and still need 증빙 (0 is needed to close a year)."""
    return {"total": total, "counted": counted, "no_evidence": no_evidence, "pending": no_evidence}
