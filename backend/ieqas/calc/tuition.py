"""등록금 부담률 (WO-04): 신규 A-3 / 모니터링 핵심2 / 실태조사 핵심1.

① foreign records counted, ② their 고지액 total, ③ their 교내 scholarship total — summed in won from form (6),
each total truncated to 천원. ④⑤⑥ come from form (10), treated the same way. Then the template formula.

Who is counted (T-09): the school type's population (학부 / 전문학사 / 대학원대학 graduate levels), semesters
2025-2 and 2026-1, fully paid by the semester's basis date, no 휴학·자퇴·환불, one row per student per semester.
Rows marked 소명자 are kept out of 소명 전 and added in 소명 후 (the 소명 waives payment/date rules, not data
errors or the population).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ieqas.calc.common import NOTE_NEEDS_EVIDENCE, apply_rule, claims_summary, evidence_required, levels
from ieqas.calc.formulas import tuition_ratio
from ieqas.calc.types import CalcContext, IndicatorValue, StudentIn
from ieqas.core.decimal_utils import won_to_thousand
from ieqas.domain import Indicator, ResultStatus, Stage

PAYMENT_FULL, PAYMENT_SPLIT, PAYMENT_PARTIAL = "완납", "분할", "일부"
SCHOLARSHIP_EXTERNAL, SCHOLARSHIP_LIVING = "교외", "생활비성"


@dataclass(frozen=True)
class TuitionRecordIn:
    row_no: int
    student_no: str
    semester: str
    billed_amount: int | None
    paid_date: date | None
    payment_method: str | None = PAYMENT_FULL
    refunded_or_leave: bool = False
    scholarship_amount: int = 0
    scholarship_type: str | None = None
    scholarship_paid_date: date | None = None
    note: str | None = None
    is_claim: bool = False
    claim_evidence: bool = False  # an evidence file attached to this student's 등록금 소명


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
    required = evidence_required(rules)
    accepted = set(rules.items("TUITION_SCHOLARSHIP_ACCEPTED"))

    seen: set[tuple[str, str]] = set()
    rows: list[TuitionRow] = []
    for rec in sorted(records, key=lambda r: r.row_no):
        hard: list[str] = []  # data or population problems: never counted, not even by 소명
        soft: list[str] = []  # payment / date rules: waived by 소명
        warnings: list[str] = []
        student = students.get(rec.student_no)
        if student is None:
            hard.append("학생 기본정보 없음")
        elif student.program_level not in population:
            hard.append(f"산출 대상 과정 아님 ({student.program_level or '과정구분 없음'})")
        if rec.semester not in basis:
            hard.append("산출 대상 학기 아님")
        if not rec.billed_amount or rec.billed_amount <= 0:
            hard.append("고지액 누락")
        key = (rec.student_no, rec.semester)
        if key in seen:
            hard.append("중복 행 (같은 학생·학기)")
        seen.add(key)

        cutoff = basis.get(rec.semester)
        if rec.refunded_or_leave:
            soft.append("휴학·자퇴·환불")
        if rec.payment_method == PAYMENT_PARTIAL:
            soft.append("일부 납부")
        elif rec.paid_date is None:
            soft.append("분할납부 미완료" if rec.payment_method == PAYMENT_SPLIT else "납부일자 누락")
        elif cutoff is not None and rec.paid_date > cutoff:
            soft.append("분할납부 미완료" if rec.payment_method == PAYMENT_SPLIT else "기준일 이후 납부")

        counted_scholarship = 0
        amount = rec.scholarship_amount or 0
        if amount > 0:
            if rec.scholarship_type in accepted:
                counted_scholarship = amount
                if rec.scholarship_paid_date is None:
                    warnings.append("장학금 입금일자 누락")
                elif cutoff is not None and rec.scholarship_paid_date > cutoff and not (rec.note or "").strip():
                    warnings.append("기준일 이후 장학금 입금: 비고에 지연사유 필요")
            elif rec.scholarship_type == SCHOLARSHIP_EXTERNAL:
                warnings.append("교외 장학금 제외")
            elif rec.scholarship_type == SCHOLARSHIP_LIVING:
                warnings.append("생활비성 지원 제외")
            else:
                warnings.append(f"장학금 구분 미인정 ({rec.scholarship_type or '구분 없음'})")

        eligible = not hard and not soft
        blocked = rec.is_claim and required and not rec.claim_evidence
        included_before = eligible and not rec.is_claim
        included_after = (eligible or (rec.is_claim and not hard)) and not blocked
        reasons = hard + soft
        if blocked:
            reasons.append("소명자: 증빙이 없어 반영하지 않음 (증빙 필수 설정)")
        elif rec.is_claim:
            reasons.append("소명자: 소명 후 값에만 반영" if included_after else "소명자: 데이터 오류로 반영 불가")
            if included_after and not rec.claim_evidence:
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
            )
        )
    return rows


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
                                           (not domestic, "내국인 집계(양식 10) 입력 필요")) if absent]
        if missing:
            status_override = ResultStatus.MISSING_INPUT
    before = _value(Stage.BEFORE, rows, domestic, ctx, status_override)
    after = _value(Stage.AFTER, rows, domestic, ctx, status_override)
    claimed = {r.student_no: r for r in records if r.is_claim}
    counted = {r.student_no for r, row in zip(records, rows, strict=True) if r.is_claim and row.included_after}
    after.detail["claims"] = claims_summary(len(claimed), len(counted),
                                            sum(1 for no in counted if not claimed[no].claim_evidence))
    if status_override == ResultStatus.MISSING_INPUT:
        for v in (before, after):
            v.warnings.extend(missing)
    if status_override == ResultStatus.EXCLUDED:
        for v in (before, after):
            v.judgment = None
            v.warnings.append("유학생이 대학원 과정에만 있어 등록금 지표를 제외합니다 (전략·선발 영역은 2개 모두 충족 필요)")
    return TuitionOutcome(before=before, after=after, rows=rows)
