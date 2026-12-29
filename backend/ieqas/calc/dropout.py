"""중도탈락률 (WO-07): 신규 C-1 / 모니터링 핵심1.

소명 전 = 공시 4-바-2 학위과정 values (B6:D6), 소명 후 = the C-1 소명 values (B10:D10, e.g. 2학기 미만 수료자 제외).
The C-1 rate cell has no formula; the 01 reports round at the third decimal, so rate = ROUND(①/②×100, 2).
The pass level depends on the size band of the school: its 학위과정 외국인 유학생 수 of 4.1 of the 평가연도 in 정보공시, without
어학연수생 (재단 회신 2026-12-28; until then 4-바-2 총계(A)).

The roster recount (D-04) — 재적 (재학·휴학) on 2025-04-01 and 자퇴·제적 in 2025-03-01..2026-02-28 — is kept in
``detail`` for the 공시 comparison (WO-09).

소명 (WO-08, D-02·D-03): the C-1 소명자 list (codes 1 2학기 미만 수료자, 2 편입·재입학, 3 기타) takes each counted
student off the 공시 중도탈락 학생수; 재적 stays the 공시 value. A student in the illegal-stay records can only be
taken off with the codes in DROPOUT_CLAIM_ILLEGAL_CODES. 소명 values typed in on the 공시 대조 page win over the list.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ieqas.calc.common import (
    NOTE_NEEDS_EVIDENCE,
    NOTE_NO_EVIDENCE_SKIPPED,
    apply_rule,
    claims_summary,
    evidence_rule,
    levels,
    registered_on,
)
from ieqas.calc.formulas import dropout_rate
from ieqas.calc.types import CalcContext, IndicatorValue, StudentIn
from ieqas.core.decimal_utils import format_decimal
from ieqas.domain import EnrollmentStatus, Indicator, ResultStatus, Stage

DROPPED_STATUSES = frozenset({EnrollmentStatus.WITHDRAWN, EnrollmentStatus.EXPELLED})


@dataclass(frozen=True)
class DropoutDisclosureIn:
    enrolled: int | None
    dropped: int | None
    claimed_enrolled: int | None = None
    claimed_dropped: int | None = None


@dataclass(frozen=True)
class DropoutClaimIn:
    """One C-1 소명자 (form 8 or the 소명 screen)."""

    student_no: str
    code: int
    term: str | None = None
    other_reason: str | None = None
    has_evidence: bool = False


@dataclass
class DropoutClaimRow:
    student_no: str
    code: int
    term: str | None
    counted: bool
    has_evidence: bool
    notes: list[str] = field(default_factory=list)
    other_reason: str | None = None  # 기타사유 (C-1 소명자 명단)
    needs_evidence: bool = False  # 증빙 필요 (WO-R1)


@dataclass
class DropoutOutcome:
    before: IndicatorValue
    after: IndicatorValue
    rows: list[DropoutClaimRow] = field(default_factory=list)


def dropped_in_window(student: StudentIn, start, end) -> bool:
    return (student.enrollment_status in DROPPED_STATUSES and student.status_changed_on is not None
            and start <= student.status_changed_on <= end)


def claim_rows(claims: list[DropoutClaimIn], students: dict[str, StudentIn], illegal: frozenset[str],
               ctx: CalcContext) -> list[DropoutClaimRow]:
    rules = ctx.rules
    codes = {int(c) for c in rules.items("DROPOUT_CLAIM_CODES")}
    illegal_codes = {int(c) for c in rules.items("DROPOUT_CLAIM_ILLEGAL_CODES")}
    start = rules.date("DROPOUT_PERIOD", param="window_start")
    end = rules.date("DROPOUT_PERIOD", param="window_end")
    evidence = evidence_rule(rules, Indicator.DROPOUT)
    rows: list[DropoutClaimRow] = []
    seen: set[str] = set()
    for c in claims:
        row = DropoutClaimRow(c.student_no, c.code, c.term, counted=False, has_evidence=c.has_evidence,
                              other_reason=c.other_reason)
        rows.append(row)
        student = students.get(c.student_no)
        if c.student_no in seen:
            row.notes.append("같은 학생의 소명이 이미 있습니다 (한 번만 반영)")
        elif c.code not in codes:
            row.notes.append(f"소명내용 {c.code}은(는) 반영하지 않는 코드입니다")
        elif c.student_no in illegal and c.code not in illegal_codes:
            row.notes.append("불법체류 기록이 있는 학생은 2학기 미만 수료자 소명으로만 제외할 수 있습니다")
        elif student is not None and not dropped_in_window(student, start, end):
            row.notes.append(f"명단상 {start.isoformat()}~{end.isoformat()} 자퇴·제적 학생이 아닙니다")
        elif evidence.blocks(c.code, c.has_evidence):
            row.needs_evidence = True
            row.notes.append(NOTE_NO_EVIDENCE_SKIPPED)
        else:
            row.counted = True
            if student is None:
                row.notes.append("학생 기본정보(양식 1)에 없는 학번: 공시 기준으로만 반영")
            if evidence.missing(c.code, c.has_evidence):
                row.needs_evidence = True
                row.notes.append(NOTE_NEEDS_EVIDENCE)
        seen.add(c.student_no)
    return sorted(rows, key=lambda r: r.term or "9999")  # C-1 명단 order (WO-V4): 25-1 → 25-2, no term last


def roster_recount(students: dict[str, StudentIn], ctx: CalcContext) -> dict:
    rules = ctx.rules
    basis = rules.date("DROPOUT_PERIOD", param="basis_date")
    start = rules.date("DROPOUT_PERIOD", param="window_start")
    end = rules.date("DROPOUT_PERIOD", param="window_end")
    allowed = levels(rules, "DROPOUT_POPULATION")
    pool = [s for s in students.values() if s.program_level in allowed]
    enrolled = sum(1 for s in pool if registered_on(s, basis))
    dropped = sum(1 for s in pool if dropped_in_window(s, start, end))
    rate = dropout_rate(dropped, enrolled)
    return {"enrolled": enrolled, "dropped": dropped, "rate": format_decimal(rate) if rate is not None else None,
            "basis_date": basis.isoformat(), "window": [start.isoformat(), end.isoformat()]}


def compute_dropout(disclosure: DropoutDisclosureIn | None, students: dict[str, StudentIn],
                    ctx: CalcContext, claims: list[DropoutClaimIn] | None = None,
                    illegal: frozenset[str] = frozenset()) -> DropoutOutcome | None:
    """None when the track has no dropout indicator (실태조사)."""
    rules = ctx.rules
    if not rules.has("DROPOUT"):
        return None
    recount = roster_recount(students, ctx)
    rows = claim_rows(claims or [], students, illegal, ctx)
    counted = [r for r in rows if r.counted]
    summary = claims_summary(len(rows), len(counted), sum(1 for r in rows if r.needs_evidence))

    def missing(stage: str) -> IndicatorValue:
        return IndicatorValue(Indicator.DROPOUT, stage, ResultStatus.MISSING_INPUT,
                              warnings=["공시 4-바-2 학위과정 재적·중도탈락 인원을 입력하세요"],
                              detail={"roster": recount})

    if disclosure is None or disclosure.enrolled is None or disclosure.dropped is None:
        after = missing(Stage.AFTER)
        after.detail["claims"] = summary
        return DropoutOutcome(missing(Stage.BEFORE), after, rows)

    band_n = ctx.total_foreign_count
    band_warning = None
    if band_n is None:
        band_n = disclosure.enrolled
        band_warning = "구간 판정: 4.1 공시 학위과정 외국인 유학생 수가 없어 공시 4-바-2의 학위과정 재적 인원으로 대신 판정했습니다"
    rule = rules.tier("DROPOUT", band_n)

    def stage_value(stage: str, enrolled: int, dropped: int) -> IndicatorValue:
        rate = dropout_rate(dropped, enrolled)
        value = IndicatorValue(
            Indicator.DROPOUT, stage, ResultStatus.OK, ratio=rate, numerator=dropped, denominator=enrolled,
            threshold=f"{rule.band_text} {rule.threshold_text}", cells={"dropped": dropped, "enrolled": enrolled},
            detail={"band_n": band_n, "roster": recount},
        )
        if rate is None:
            value.status = ResultStatus.NOT_COMPUTABLE
            value.warnings.append("산출 불가: 재적 인원이 0명입니다")
        apply_rule(value, rule)
        if band_warning:
            value.warnings.append(band_warning)
        return value

    before = stage_value(Stage.BEFORE, disclosure.enrolled, disclosure.dropped)
    list_dropped = max(disclosure.dropped - len(counted), 0)
    manual = disclosure.claimed_dropped is not None or disclosure.claimed_enrolled is not None
    after = stage_value(
        Stage.AFTER,
        disclosure.claimed_enrolled if disclosure.claimed_enrolled is not None else disclosure.enrolled,
        disclosure.claimed_dropped if disclosure.claimed_dropped is not None else list_dropped,
    )
    after.detail["claims"] = summary
    after.detail["claim_source"] = "manual" if manual else ("list" if rows else "none")
    after.detail["list_dropped"] = list_dropped
    if len(counted) > disclosure.dropped:
        after.warnings.append(f"반영한 소명자 {len(counted)}명이 공시 중도탈락 학생수({disclosure.dropped}명)보다 많습니다")
    if manual and rows and disclosure.claimed_dropped is not None and disclosure.claimed_dropped != list_dropped:
        after.warnings.append(f"직접 입력한 소명 중도탈락 학생수({disclosure.claimed_dropped}명)가 소명자 목록으로 계산한 값"
                              f"({list_dropped}명)과 다릅니다. 직접 입력값을 씁니다")
    if (recount["enrolled"], recount["dropped"]) != (disclosure.enrolled, disclosure.dropped):
        before.warnings.append(
            f"명단 재계산(재적 {recount['enrolled']}명·탈락 {recount['dropped']}명)이 공시값"
            f"(재적 {disclosure.enrolled}명·탈락 {disclosure.dropped}명)과 다릅니다"
        )
    return DropoutOutcome(before, after, rows)
