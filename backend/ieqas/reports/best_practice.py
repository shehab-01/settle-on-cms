"""근거 자료 for the 우수사례 보고서 (WO-31): the school's values of the 평가연도 in one table, to write the 우수사례 from.
Whole-school values only, never a student. The rows have the numbers of the 재단's own 목차."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from ieqas.calc.types import CalcContext, IndicatorValue
from ieqas.domain import Indicator, ResultStatus
from ieqas.reports.content import settings, shown_values

COLUMNS = ("목차", "지표", "산출 기간", "소명 전 산출 근거", "소명 전(%)", "소명 후 산출 근거", "소명 후(%)", "심사기준", "비고")
NUMBERS = {Indicator.ILLEGAL_STAY: "Ⅰ-1", Indicator.DROPOUT: "Ⅰ-2", Indicator.TUITION: "Ⅰ-3", Indicator.LAW_EDU: "Ⅰ-4",
           Indicator.LANG_NEW: "Ⅰ-8", Indicator.LANG_ENROLLED: "Ⅰ-8"}
NAMES = {Indicator.ILLEGAL_STAY: "불법체류율", Indicator.DROPOUT: "중도탈락률", Indicator.TUITION: "외국인 유학생 등록금 부담률",
         Indicator.LAW_EDU: "한국법령 이해교육 이수율", Indicator.LANG_NEW: "유학생 공인 언어능력 (신입)",
         Indicator.LANG_ENROLLED: "유학생 공인 언어능력 (재학)"}
COUNTS = {
    Indicator.ILLEGAL_STAY: "불법체류 {count}명 / 재적 {enrolled}명",
    Indicator.DROPOUT: "중도탈락 {dropped}명 / 재적 {enrolled}명",
    Indicator.TUITION: "외국인 {b}명: 납입 {c}천원, 장학금 {d}천원\n내국인 {e}명: 납입 {f}천원, 장학금 {g}천원",
    Indicator.LAW_EDU: "이수 {participants}명 / 재학 {enrolled}명",
}
REFERENCE = "참고용: 공식 불법체류율은 법무부가 산정하며 대학에 공개되지 않습니다"


@dataclass(frozen=True)
class Row:
    number: str
    name: str
    period: str
    counts_before: str
    before: str
    counts_after: str
    after: str
    threshold: str
    note: str


def period_of_form(year: int) -> str | None:
    """대상 기간 as the 재단's form of the year prints it; None until that form is here."""
    return settings()["best_practice"]["periods"].get(year)


def _day(d: date | str) -> str:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return f"{d.year}.{d.month}.{d.day}."


def _period(key: str, ctx: CalcContext, value: IndicatorValue) -> str:
    """What the value covers: the 산출 기간 of the indicator, not the 대상 기간 of the 우수사례."""
    rules = ctx.rules
    if key == Indicator.DROPOUT:
        start, end, basis = (rules.date("DROPOUT_PERIOD", param=p) for p in ("window_start", "window_end", "basis_date"))
        return f"{_day(start)}~{_day(end)} (재적 {_day(basis)})"
    if key == Indicator.TUITION:
        return ", ".join(
            f"{term}학기 ({_day(rules.date('TUITION_BASIS_DATE', variant=ctx.tuition_basis_option, param=term))} 기준)"
            for term in rules.items("TUITION_SEMESTERS"))
    if key == Indicator.LANG_NEW:
        return ", ".join(f"{term}학기" for term in rules.items("LANG_NEW_TERMS")) + " 신입생"
    if key == Indicator.LANG_ENROLLED:
        return f"{_day(rules.date('LANG_ENR_BASIS_DATE'))} 재학생"
    if "window" not in value.detail:  # nothing was calculated
        return ""
    start, end = value.detail["window"]
    if key == Indicator.ILLEGAL_STAY:
        return f"{_day(start)} 초과~{_day(end)} (재적 {_day(value.detail['basis_date'])})"
    return f"{_day(start)}~{_day(end)} (재학 {_day(value.detail['basis_date'])})"


def _counts(key: str, value: IndicatorValue, cells: dict[str, str]) -> str:
    if not cells:
        return ""
    if key in COUNTS:
        try:
            return COUNTS[key].format_map(cells)
        except KeyError:  # a part has not been entered
            return ""
    return f"기준 충족 {value.numerator:,}명 / 전체 {value.denominator:,}명"


def rows(outcomes: dict, ctx: CalcContext) -> list[Row]:
    out = []
    for key, number in NUMBERS.items():
        if (o := outcomes.get(key)) is None:
            continue
        before, after = shown_values(o.before), shown_values(o.after)
        note = REFERENCE if key == Indicator.ILLEGAL_STAY else ""
        if not after:
            note = "해당 없음" if o.after.status == ResultStatus.EXCLUDED else "입력된 값 없음"
        out.append(Row(number, NAMES[key], _period(key, ctx, o.after), _counts(key, o.before, before),
                       before.get("ratio", ""), _counts(key, o.after, after), after.get("ratio", ""),
                       o.after.threshold or "", note))
    return out
