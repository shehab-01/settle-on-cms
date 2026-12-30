"""등록금 부담률 (WO-04): 신규 A-3 / 모니터링 핵심2 / 실태조사 핵심1.

① foreign records counted, ② their 고지액 total, ③ their 교내 scholarship total — summed in won from form (6),
each total truncated to 천원. ④⑤⑥ come from form (10), treated the same way. Then the template formula.

Who is counted (T-09): the school type's population (학부 / 전문학사 / 대학원대학 graduate levels), semesters
2025-2 and 2026-1, fully paid by the semester's basis date, one row per student per semester.
Rows marked 소명자 are kept out of 소명 전 and added in 소명 후 (the 소명 waives the payment/date rules that
rule_configs TUITION_CLAIM_WAIVES lists (WO-V11), not data errors or the population).

WO-19 (T-14~T-18): a refund (even partial), or 휴학·자퇴·제적 in the semester by the student's 학적, excludes the
row; so does a 복학 student whose payment was made before the semester's payment window. Only scholarships marked
지급확정 and 결산서 반영 count (blank = not counted, revision 9). A scholarship above the 고지액 is kept as entered and warned about.
The roster is listed by semester (25-2 → 26-1), then by row.

WO-18 (X-03): a row that would count but has a required item blank (고지액, 납부방식, 환불여부, 장학금 구분·
지급확정·결산서 반영, or the student's 과정구분 / 학적변동일) is 미입력, and so is a semester missing from form (10); the
indicator is then 확정 불가 (``ieqas.calc.missing``). 복학일 not given in form (6) is taken from form (1): a
student now 재학 with a 학적변동일 came back (복학) on that day.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ieqas.calc import missing as gaps_mod
from ieqas.calc.common import (
    NOTE_NEEDS_EVIDENCE,
    NOTE_NO_EVIDENCE_SKIPPED,
    apply_rule,
    came_back_after,
    came_back_note,
    claims_summary,
    evidence_rule,
    levels,
    status_on,
)
from ieqas.calc.formulas import tuition_ratio
from ieqas.calc.types import CalcContext, IndicatorValue, StudentIn
from ieqas.core.decimal_utils import won_to_thousand
from ieqas.core.terms import term_end
from ieqas.domain import EnrollmentStatus, Indicator, ResultStatus, Stage, claim_label

PAYMENT_FULL, PAYMENT_SPLIT, PAYMENT_PARTIAL = "완납", "분할", "일부"
SCHOLARSHIP_EXTERNAL, SCHOLARSHIP_LIVING = "교외", "생활비성"
# 학적 at the end of the semester that means the semester was not completed (T-14).
NOT_COMPLETED = {EnrollmentStatus.LEAVE: "휴학", EnrollmentStatus.WITHDRAWN: "자퇴", EnrollmentStatus.EXPELLED: "제적"}
# Reasons a 소명 can waive, by the names TUITION_CLAIM_WAIVES uses.
WAIVE_REFUND, WAIVE_LEAVE, WAIVE_PARTIAL = "환불", "휴학·자퇴·제적", "일부 납부"
WAIVE_SPLIT, WAIVE_NO_DATE, WAIVE_LATE = "분할납부 미완료", "납부일자 누락", "기준일 이후 납부"
WAIVE_EARLY_RETURN = "기준학기 이전 납부 후 복학"
WAIVABLE = (WAIVE_REFUND, WAIVE_LEAVE, WAIVE_PARTIAL, WAIVE_SPLIT, WAIVE_NO_DATE, WAIVE_LATE, WAIVE_EARLY_RETURN)
REASON_NO_BILLED, REASON_NO_LEVEL = "고지액 누락", "과정구분 미입력"
STUDENT_FIELDS = frozenset({"program_level", "enrollment_status", "status_changed_on"})  # form (1) items


@dataclass(frozen=True)
class TuitionRecordIn:
    row_no: int
    student_no: str
    semester: str
    billed_amount: int | None
    paid_date: date | None
    payment_method: str | None = PAYMENT_FULL
    refunded_or_leave: bool = False  # the old combined 휴학·자퇴·환불 column
    scholarship_amount: int = 0
    scholarship_type: str | None = None
    scholarship_paid_date: date | None = None
    note: str | None = None
    is_claim: bool = False
    claim_evidence: bool = False  # an evidence file attached to this student's 등록금 소명
    refunded: bool | None = None  # 환불여부 (T-14); None = not entered
    returned_on: date | None = None  # 복학일 (T-15)
    scholarship_confirmed: bool | None = None  # 장학금 지급 확정 (T-16); None = not entered
    scholarship_settled: bool | None = None  # 교비회계 결산서 반영 (T-16); None = not entered
    claim_reason: int | None = None  # 소명 사유 (ROW_CLAIM_REASONS); None = 미입력
    claim_memo: str | None = None
    paid_amount: int | None = None  # 납부액, when the school's file holds 납부액 instead of 고지액 (U-18)


@dataclass(frozen=True)
class DomesticIn:
    semester: str
    student_count: int
    tuition_total: int  # won
    scholarship_total: int  # won


@dataclass
class TuitionRow:
    row_no: int
    student_no: str
    semester: str
    included_before: bool
    included_after: bool
    billed_amount: int
    counted_scholarship: int
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    is_claim: bool = False
    missing: list[str] = field(default_factory=list)  # 미입력 items (form column keys) of a row that would count
    optional: list[str] = field(default_factory=list)  # blank items that are read one way and may be corrected
    # as entered, for the A-3 세부현황 명단 (form columns 6~8)
    paid_date: date | None = None
    scholarship_amount: int = 0
    scholarship_paid_date: date | None = None
    claim_reason: int | None = None
    claim_label: str | None = None
    claim_memo: str | None = None
    needs_evidence: bool = False  # 증빙 필요 (WO-R1)


@dataclass
class TuitionOutcome:
    before: IndicatorValue
    after: IndicatorValue
    rows: list[TuitionRow]


def classify_records(
    records: list[TuitionRecordIn], students: dict[str, StudentIn], ctx: CalcContext
) -> list[TuitionRow]:
    rules = ctx.rules
    population = levels(rules, "TUITION_POPULATION")
    semesters = rules.items("TUITION_SEMESTERS")
    basis = {s: rules.date("TUITION_BASIS_DATE", variant=ctx.tuition_basis_option, param=s) for s in semesters}
    pay_window = {s: rules.date("TUITION_PAY_WINDOW_START", param=s) for s in semesters}
    evidence = evidence_rule(rules, Indicator.TUITION)
    accepted = set(rules.items("TUITION_SCHOLARSHIP_ACCEPTED"))
    waives = set(rules.items("TUITION_CLAIM_WAIVES"))

    seen: set[tuple[str, str]] = set()
    rows: list[TuitionRow] = []
    for rec in sorted(records, key=lambda r: r.row_no):
        hard: list[str] = []  # data or population problems: never counted, not even by 소명
        soft: list[str] = []  # payment / date rules: waived by 소명 where the rule lists them
        locked: list[str] = []  # the soft reasons the rule does not let a 소명 waive

        def exclude(text: str, *names: str) -> None:
            soft.append(text)
            if not waives.issuperset(names):
                locked.append(text)

        warnings: list[str] = []
        gaps: list[str] = []  # 미입력: blank required items (they block the judgment, not just this row)
        gap_reasons: list[str] = []  # hard reasons that only come from a blank item
        student = students.get(rec.student_no)
        student_gaps = gaps_mod.student_gaps(student) & STUDENT_FIELDS if student is not None else set()
        if student is None:
            hard.append("학생 기본정보 없음")
        elif not student.program_level:
            gaps.append("program_level")
            gap_reasons.append(REASON_NO_LEVEL)
        elif student.program_level not in population:
            hard.append(f"산출 대상 과정 아님 ({student.program_level})")
        if rec.semester not in basis:
            hard.append("산출 대상 학기 아님")
        if not rec.billed_amount or rec.billed_amount <= 0:
            gaps.append("billed_amount")
            gap_reasons.append(f"{REASON_NO_BILLED} (납부액만 있음: 고지액 필요)" if rec.paid_amount else REASON_NO_BILLED)
        key = (rec.student_no, rec.semester)
        if key in seen:
            hard.append("중복 행 (같은 학생·학기)")
        seen.add(key)

        cutoff = basis.get(rec.semester)
        if rec.refunded:
            exclude("환불", WAIVE_REFUND)
        if rec.refunded_or_leave:
            exclude("휴학·자퇴·환불", WAIVE_REFUND, WAIVE_LEAVE)  # the old column does not say which
        elif rec.refunded is None:
            gaps.append("refunded")
        end = term_end(rec.semester) if rec.semester in basis else None
        if student_gaps & {"enrollment_status", "status_changed_on"}:
            gaps += sorted(student_gaps & {"enrollment_status", "status_changed_on"})  # 학적 on the day unknown
        elif student is not None and end is not None:
            status = status_on(student, end)
            if status in NOT_COMPLETED:
                exclude(f"{NOT_COMPLETED[status]} (학적: 해당 학기 미이수)", WAIVE_LEAVE)
        if rec.payment_method is None:
            gaps.append("payment_method")  # counted as 완납, but 분할 would need the last payment by the basis date
        if rec.payment_method == PAYMENT_PARTIAL:
            exclude("일부 납부", WAIVE_PARTIAL)
        elif rec.paid_date is None or (cutoff is not None and rec.paid_date > cutoff):
            unpaid = WAIVE_NO_DATE if rec.paid_date is None else WAIVE_LATE
            reason = WAIVE_SPLIT if rec.payment_method == PAYMENT_SPLIT else unpaid
            exclude(reason, reason)
        window = pay_window.get(rec.semester)
        returned_on = rec.returned_on or _returned_on(student)
        if returned_on is not None and end is not None and returned_on <= end and rec.paid_date is not None:
            if window is not None and rec.paid_date < window:
                exclude("기준학기 이전 납부 후 복학", WAIVE_EARLY_RETURN)
        paid_early = window is not None and rec.paid_date is not None and rec.paid_date < window
        ask_return = paid_early and rec.returned_on is None and not hard and set(soft) <= {WAIVE_EARLY_RETURN}

        counted_scholarship = 0
        amount = rec.scholarship_amount or 0
        if amount > 0 and rec.billed_amount and amount > rec.billed_amount:
            warnings.append("장학금이 고지액보다 많음: 보정하지 않고 입력값대로 반영")
        if amount > 0:
            if rec.scholarship_type is None:
                gaps.append("scholarship_type")
            elif rec.scholarship_type in accepted:
                unknown = [k for k in ("scholarship_confirmed", "scholarship_settled") if getattr(rec, k) is None]
                gaps += unknown
            if rec.scholarship_type in accepted and rec.scholarship_confirmed is False:
                warnings.append("지급 미확정 장학금 제외")
            elif rec.scholarship_type in accepted and rec.scholarship_settled is False:
                warnings.append("결산서 미반영 장학금 제외")
            elif rec.scholarship_type in accepted and unknown:
                labels = "·".join(gaps_mod.FIELD_LABELS[k] for k in unknown)
                warnings.append(f"{labels} 미입력: 장학금을 집계에서 뺌 (잠정)")
            elif rec.scholarship_type in accepted:
                counted_scholarship = amount
                if rec.scholarship_paid_date is None:
                    warnings.append("장학금 입금일자 누락")
                elif cutoff is not None and rec.scholarship_paid_date > cutoff and not (
                    rec.note or rec.claim_memo or "").strip():
                    warnings.append("기준일 이후 장학금 입금: 비고에 지연사유 필요")
            elif rec.scholarship_type == SCHOLARSHIP_EXTERNAL:
                warnings.append("교외 장학금 제외")
            elif rec.scholarship_type == SCHOLARSHIP_LIVING:
                warnings.append("생활비성 지원 제외")
            else:
                warnings.append(f"장학금 구분 미인정 ({rec.scholarship_type or '구분 없음'})")

        waived = rec.is_claim and not locked
        would_count = not hard and (not soft or waived)
        # 복학일 blank = form (1)'s 학적변동일; it matters only when paid early.
        optional = ["returned_on"] if ask_return else []
        hard += gap_reasons
        eligible = not hard and not soft
        countable = eligible or (waived and not hard)
        needs_evidence = rec.is_claim and countable and evidence.missing(rec.claim_reason, rec.claim_evidence)
        blocked = needs_evidence and evidence.skip
        included_before = eligible and not rec.is_claim
        included_after = countable and not blocked
        reasons = hard + soft
        if blocked:
            reasons.append(NOTE_NO_EVIDENCE_SKIPPED)
        elif rec.is_claim:
            if included_after:
                reasons.append("소명자: 소명 후 값에만 반영")
            elif hard:
                reasons.append("소명자: 데이터 오류로 반영 불가")
            else:
                reasons.append(f"소명자: 소명으로 인정하지 않는 사유 ({', '.join(locked)})")
            if needs_evidence:
                warnings.append(NOTE_NEEDS_EVIDENCE)
        rows.append(
            TuitionRow(
                row_no=rec.row_no,
                student_no=rec.student_no,
                semester=rec.semester,
                included_before=included_before,
                included_after=included_after,
                billed_amount=rec.billed_amount or 0,
                counted_scholarship=counted_scholarship,
                reasons=reasons,
                warnings=warnings,
                is_claim=rec.is_claim,
                missing=gaps if would_count else [],
                optional=optional,
                paid_date=rec.paid_date,
                scholarship_amount=rec.scholarship_amount or 0,
                scholarship_paid_date=rec.scholarship_paid_date,
                claim_reason=rec.claim_reason if rec.is_claim else None,
                claim_label=claim_label(Indicator.TUITION, rec.claim_reason) if rec.is_claim else None,
                claim_memo=rec.claim_memo if rec.is_claim else None,
                needs_evidence=needs_evidence,
            )
        )
    return rows


def _returned_on(student: StudentIn | None):
    """복학일 from form (1): a student now 재학 with a 학적변동일 came back on that day (T-15)."""
    if student is not None and student.enrollment_status == EnrollmentStatus.ENROLLED:
        return student.status_changed_on
    return None


def _came_back(rows: list[TuitionRow], students: dict[str, StudentIn], ctx: CalcContext) -> set[str]:
    """Students whose payment is left out as 휴학 only by reading their 학적변동일 as the 복학일."""
    population, semesters = levels(ctx.rules, "TUITION_POPULATION"), ctx.rules.items("TUITION_SEMESTERS")
    return {r.student_no for r in rows if not r.included_before and r.semester in semesters
            and (s := students.get(r.student_no)) is not None and s.program_level in population
            and came_back_after(s, term_end(r.semester))}


def missing_items(rows: list[TuitionRow], domestic: list[DomesticIn], ctx: CalcContext) -> list[gaps_mod.MissingItem]:
    """미입력 of the tuition indicator: row items, the students' form (1) items, and form (10) semesters."""
    items: dict[tuple, gaps_mod.MissingItem] = {}
    for row in rows:
        for f in row.missing:
            if f in STUDENT_FIELDS:
                item = gaps_mod.MissingItem(gaps_mod.FORM_STUDENTS, f, student_no=row.student_no)
            else:
                item = gaps_mod.MissingItem(gaps_mod.FORM_TUITION, f, student_no=row.student_no,
                                            semester=row.semester, row_no=row.row_no)
            items.setdefault((item.source, item.field, item.student_no, item.semester), item)
    if domestic:
        entered = {d.semester for d in domestic}
        for sem in ctx.rules.items("TUITION_SEMESTERS"):
            if sem not in entered:
                item = gaps_mod.MissingItem(gaps_mod.FORM_DOMESTIC, "semester", semester=sem)
                items[(item.source, item.field, None, sem)] = item
    return list(items.values())


def roster_order(rows: list[TuitionRow], ctx: CalcContext) -> list[TuitionRow]:
    """The form's 명단 order (T-17, WO-V4): semesters as the rules list them (25-2 → 26-1), 소명자 first in each,
    then the upload row."""
    order = {s: i for i, s in enumerate(ctx.rules.items("TUITION_SEMESTERS"))}
    return sorted(rows, key=lambda r: (order.get(r.semester, len(order)), r.semester, not r.is_claim,
                                       r.row_no))


def _value(stage: str, rows: list[TuitionRow], domestic: list[DomesticIn], ctx: CalcContext,
           status_override: str | None) -> IndicatorValue:
    included = [r for r in rows if (r.included_before if stage == Stage.BEFORE else r.included_after)]
    semesters = set(ctx.rules.items("TUITION_SEMESTERS"))
    dom = [d for d in domestic if d.semester in semesters]
    cells = {
        "b": len(included),
        "c": won_to_thousand(sum(r.billed_amount for r in included)),
        "d": won_to_thousand(sum(r.counted_scholarship for r in included)),
        "e": sum(d.student_count for d in dom),
        "f": won_to_thousand(sum(d.tuition_total for d in dom)),
        "g": won_to_thousand(sum(d.scholarship_total for d in dom)),
    }
    rule = ctx.rules.get("TUITION", variant="capital" if ctx.is_capital else "non_capital")
    value = IndicatorValue(indicator=Indicator.TUITION, stage=stage, status=ResultStatus.OK, cells=cells,
                           threshold=rule.threshold_text)
    if status_override is not None:
        value.status = status_override
        return value
    value.ratio = tuition_ratio(**cells)
    value.numerator = cells["c"] - cells["d"]
    value.denominator = cells["f"] - cells["g"]
    if value.ratio is None:
        value.status = ResultStatus.NOT_COMPUTABLE
        value.warnings.append("산출 불가: 분모가 0입니다 (①, ④ 또는 ⑤-⑥)")
    apply_rule(value, rule)
    return value


def compute_tuition(
    records: list[TuitionRecordIn], students: dict[str, StudentIn], domestic: list[DomesticIn], ctx: CalcContext
) -> TuitionOutcome:
    rows = classify_records(records, students, ctx)
    status_override: str | None = None
    population = levels(ctx.rules, "TUITION_POPULATION")
    grad_only_rule = ctx.rules.find("TUITION_GRAD_ONLY")
    if grad_only_rule is not None and not any(s.program_level in population for s in students.values()):
        status_override = ResultStatus.EXCLUDED  # 편람 p.19: 대학원 과정에만 유학생 → 등록금 지표 제외
    else:
        missing = [msg for absent, msg in ((not records, "등록금·장학금 내역(양식 6) 업로드 필요"),
                                           (not domestic, "내국인 집계 입력 필요")) if absent]
        if missing:
            status_override = ResultStatus.MISSING_INPUT
    before = _value(Stage.BEFORE, rows, domestic, ctx, status_override)
    after = _value(Stage.AFTER, rows, domestic, ctx, status_override)
    if status_override is None:
        for v in (before, after):
            gaps_mod.mark_missing(v, missing_items(rows, domestic, ctx))
        if came_back := _came_back(rows, students, ctx):
            for v in (before, after):
                v.warnings.append(came_back_note(came_back, "해당 학기", "그 학기 등록금을 집계에서 뺐습니다"))
    claimed = {r.student_no: r for r in records if r.is_claim}
    counted = {row.student_no for row in rows if row.is_claim and row.included_after}
    after.detail["claims"] = claims_summary(len(claimed), len(counted),
                                            len({row.student_no for row in rows if row.needs_evidence}))
    if status_override == ResultStatus.MISSING_INPUT:
        for v in (before, after):
            v.warnings.extend(missing)
    if status_override == ResultStatus.EXCLUDED:
        for v in (before, after):
            v.judgment = None
            v.warnings.append("유학생이 대학원 과정에만 있어 등록금 지표를 제외합니다 (전략·선발 영역은 2개 모두 충족 필요)")
    return TuitionOutcome(before=before, after=after, rows=roster_order(rows, ctx))
