"""불법체류율 (WO-07, 기본요건): 확정 인원 ÷ 평가연도 4.1 재적 (incl. 공동운영생·교환·방문).

법무부 computes the official value and does not publish it, so SettleOn shows a reference value (I-01): the
school's 법무부 count if it has one, else an estimate from form (5) — distinct students confirmed in the
12 months up to 2026-04-01 (default 5). 불법체류자 cannot be removed by 소명, so 소명 전 = 소명 후.

Size bands below 150 (전문대 30) judge the head count; larger bands judge the rate. When the dropout indicator passes,
the alternative rate (3%, under 200 students 4%) is allowed for a track whose rule ILLEGAL_STAY_ALT is Y (모니터링).
실태조사 bands mark 부실.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

from ieqas.calc.common import judge, missing_value, registered_on
from ieqas.calc.types import CalcContext, IndicatorValue, StudentIn
from ieqas.core.decimal_utils import percent
from ieqas.core.terms import months_before
from ieqas.domain import Indicator, Judgment, ResultStatus, Stage
from ieqas.rules.engine import Rule

UNIT_PERSONS = "명"
SOURCE_OFFICIAL, SOURCE_ESTIMATE = "official", "estimate"


@dataclass(frozen=True)
class IllegalStayIn:
    student_no: str
    confirmed_on: date


@dataclass
class IllegalStayOutcome:
    before: IndicatorValue
    after: IndicatorValue


def _judge(rule: Rule, count: int, rate) -> str:
    return judge(rule, count if rule.unit == UNIT_PERSONS else rate)


def compute_illegal_stay(records: list[IllegalStayIn], students: dict[str, StudentIn], ctx: CalcContext,
                         dropout_passed: bool | None = None) -> IllegalStayOutcome:
    rules = ctx.rules
    if ctx.enrolled_foreign_count is None and not students:
        msg = "재적 외국인학생 수(4.1 기준)를 입력하거나 학생 기본정보(양식 1)를 업로드하세요"
        return IllegalStayOutcome(missing_value(Indicator.ILLEGAL_STAY, Stage.BEFORE, msg),
                                  missing_value(Indicator.ILLEGAL_STAY, Stage.AFTER, msg))
    basis = rules.date("ILLEGAL_STAY_ESTIMATE", param="basis_date")
    window_start = months_before(basis, int(rules.number("ILLEGAL_STAY_ESTIMATE", param="window_months")))
    warnings = ["참고용: 공식 불법체류율은 법무부가 산정하며 대학에 공개되지 않습니다"]

    if ctx.illegal_stay_count_official is not None:
        count, source = ctx.illegal_stay_count_official, SOURCE_OFFICIAL
    else:
        in_window = {r.student_no for r in records if window_start < r.confirmed_on <= basis}
        count, source = len(in_window), SOURCE_ESTIMATE
        warnings.append(f"참고용 추정: 양식(5) 기록 중 {window_start.isoformat()} 초과 ~ {basis.isoformat()} 확인 인원")
        unknown = sorted(no for no in in_window if no not in students)
        if unknown:
            warnings.append(f"학생 명단에 없는 학번 {len(unknown)}명: {', '.join(unknown)}")

    if ctx.enrolled_foreign_count is not None:
        enrolled = ctx.enrolled_foreign_count
    else:
        enrolled = sum(1 for s in students.values() if registered_on(s, basis))
        warnings.append("재적 인원 미입력: 학위과정 명단의 4.1 재적(재학·휴학)으로 계산했습니다(공동운영생·교환·방문 미포함)")

    rate = percent(count, enrolled)
    primary = rules.tier("ILLEGAL_STAY", enrolled, variant="primary")
    judgment = _judge(primary, count, rate)
    applied, alt = primary, None
    alt_allowed = rules.has("ILLEGAL_STAY_ALT") and rules.text("ILLEGAL_STAY_ALT") == "Y"
    if judgment == Judgment.NOT_MET and dropout_passed and alt_allowed:
        alt = rules.tier("ILLEGAL_STAY", enrolled, variant="alt")
        if _judge(alt, count, rate) == Judgment.MET:
            judgment, applied = Judgment.MET, alt

    value = IndicatorValue(
        Indicator.ILLEGAL_STAY, Stage.BEFORE, ResultStatus.OK if enrolled else ResultStatus.NOT_COMPUTABLE,
        ratio=rate, numerator=count, denominator=enrolled, judgment=judgment,
        threshold=f"{applied.band_text} {applied.threshold_text}",
        cells={"count": count, "enrolled": enrolled}, warnings=warnings,
        detail={"source": source, "basis_date": basis.isoformat(), "window": [window_start.isoformat(), basis.isoformat()],
                "rule": "alt" if applied is alt else "primary",
                "primary_threshold": f"{primary.band_text} {primary.threshold_text}",
                "alt_threshold": f"{alt.band_text} {alt.threshold_text}" if alt else None,
                "reference_only": True},
    )
    x = count if applied.unit == UNIT_PERSONS else rate
    value.margin, value.unit = applied.margin(x), applied.unit
    if not enrolled:
        value.judgment = judge(primary, None)  # default 12: 산출 불가 counts against the school
        value.margin = None
        value.warnings.append("산출 불가: 재적 인원이 0명입니다")
    return IllegalStayOutcome(value, replace(value, stage=Stage.AFTER, warnings=list(warnings),
                                             cells=dict(value.cells), detail=dict(value.detail)))
