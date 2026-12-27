"""판정 기준 per 평가연도 (WO-R5): 2025 is 2026 with the 차이표 items only; 2027 is 2026 one year later."""

from __future__ import annotations

import dataclasses
from datetime import date
from decimal import Decimal

import pytest

from ieqas.calc.illegal_stay import compute_illegal_stay
from ieqas.calc.language import LangClaimIn, LanguageScoreIn, compute_lang_new
from ieqas.calc.types import CalcContext
from ieqas.pipeline import calculate
from ieqas.rules.loader import _moved, load_seed_rules, move_years, seed_ruleset, seed_years
from tests import ieqas_sample as sample
from tests.builders import roster, student
from tests.test_ieqas_recalc_db import rich_data

DIFFERENT_IN_2025 = {  # 차이표 1~3, 5 and the two notices (2, 7)
    ("LANG_EN_SCORE", "TOEFL_IBT"), ("LANG_EN_SCALE_MAX", "TOEFL_IBT"), ("CLAIM_NOTICE", "lang"),
    ("CLAIM_NOTICE", "evidence"), ("LANG_CAP", ""), ("LANG_CAP_COMPLETION_MONTHS", ""), ("ILLEGAL_STAY_ALT", ""),
    ("LANG_CAP_COMPLETION_SAME_DAY", ""), ("LANG_NEW", ""),  # 개정 8
}
DATED = {"DROPOUT_PERIOD", "ILLEGAL_STAY_ESTIMATE", "LANG_ENR_BASIS_DATE", "LANG_NEW_TERMS", "LAW_PERIOD",
         "TUITION_BASIS_DATE", "TUITION_PAY_WINDOW_START", "TUITION_SEMESTERS"}


def content(r) -> tuple:
    return tuple(getattr(r, f.name) for f in dataclasses.fields(r) if f.name not in ("source", "status", "rule_key"))


def ctx(year: int, track: str = "monitoring", **kw) -> CalcContext:
    return CalcContext(track=track, school_type="univ4",
                       rules=seed_ruleset(track=track, school_type="univ4", year=year), **kw)


def moved(value, years: int):
    """The same data ``years`` later: every date and semester in it."""
    if isinstance(value, date):
        return date.fromisoformat(_moved(value.isoformat(), years))
    if isinstance(value, str):
        return _moved(value, years)
    if dataclasses.is_dataclass(value):
        return dataclasses.replace(value, **{f.name: moved(getattr(value, f.name), years)
                                             for f in dataclasses.fields(value) if f.init})
    if isinstance(value, dict):
        return {k: moved(v, years) for k, v in value.items()}
    return [moved(v, years) for v in value] if isinstance(value, list) else value


def test_2025_differs_from_2026_only_where_the_table_says() -> None:
    base = {content(move_years(r, -1)) for r in load_seed_rules(2026)}
    own = {content(r) for r in load_seed_rules(2025)}
    names = [f.name for f in dataclasses.fields(load_seed_rules(2025)[0]) if f.name not in ("source", "status", "rule_key")]
    pick = lambda c: (c[names.index("indicator")], c[names.index("variant")])  # noqa: E731
    assert {pick(c) for c in base ^ own} == DIFFERENT_IN_2025
    survey = seed_ruleset(track="survey", school_type="univ4", year=2025)
    assert survey.number("LANG_CAP") == 5  # 차이표 4: the same


@pytest.mark.parametrize(("track", "text", "alt"), [
    ("new", "30% 이상", "Y"), ("monitoring", "40% 이상 (2025 기준 확인 중)", "N"), ("survey", "10% 미만 부실", None)])
def test_2025_new_student_rate_and_alternative_rate(track, text, alt) -> None:
    """개정 8 (answer 1): 신규 30, 실태조사 10, 모니터링 unsettled, which is said with the value; 3%·4% 단서 for 신규 only."""
    rules = seed_ruleset(track=track, school_type="univ4", year=2025)
    assert rules.get("LANG_NEW").threshold_text == text
    assert (rules.text("ILLEGAL_STAY_ALT") if alt else rules.find("ILLEGAL_STAY_ALT")) == alt
    assert "확인 중" not in seed_ruleset(track=track, school_type="univ4", year=2026).get("LANG_NEW").threshold_text


def test_dates_move_with_the_year_and_nothing_else() -> None:
    a, b = load_seed_rules(2026), load_seed_rules(2027)
    assert len(a) == len(b) and {r.year for r in b} == {2027}
    changed = {x.indicator for x, y in zip(a, b, strict=True) if (x.param, x.value_text) != (y.param, y.value_text)}
    assert changed == DATED
    assert all((x.value, x.lower_bound, x.valid_from, x.valid_to) == (y.value, y.lower_bound, y.valid_from, y.valid_to)
               for x, y in zip(a, b, strict=True))
    r = seed_ruleset(track="new", school_type="univ4", year=2027)
    assert r.items("TUITION_SEMESTERS") == ["2026-2", "2027-1"]
    assert r.date("TUITION_BASIS_DATE", variant="option1", param="2027-1") == date(2027, 4, 1)
    assert "2027 편람" in r.get("LAW_EDU").status
    assert _moved("2026-02-28", 2) == "2028-02-29" and _moved("2028-02-29", -1) == "2027-02-28"
    assert _moved("1,2,3", 1) == "1,2,3" and _moved("서울특별시,경기도", 1) == "서울특별시,경기도"


@pytest.mark.parametrize("year", seed_years())
@pytest.mark.parametrize("track", ["new", "monitoring", "survey"])
def test_the_same_school_a_year_apart_gets_the_same_values(year, track) -> None:
    """The sample has none of the 차이표 cases, so every indicator must come out the same (신입 언어 has another rate
    in 2025, which the sample passes too)."""
    settings = {k: v for k, v in sample.SETTINGS.items() if k in {f.name for f in dataclasses.fields(CalcContext)}}

    def values(y):
        out = calculate(moved(rich_data(), y - 2026), ctx(y, track, **settings))
        return out.verdict.verdict, {(str(k), s): (v.numerator, v.denominator, v.ratio, v.judgment,
                                      None if k == "lang_new" else v.threshold)
                                     for k, o in out.outcomes.items() if o is not None for s, v in (("b", o.before), ("a", o.after))}

    assert values(year) == values(2026)


def test_the_four_items_calculate_differently_in_2025() -> None:
    def toefl(year, score, on):
        people = roster(student("a", entry_track="영어트랙", admission_term=f"{year}-1", admission_date=date(year, 3, 2)))
        s = LanguageScoreIn(1, "a", "TOEFL_IBT", score=Decimal(score), test_date=on)
        return compute_lang_new(people, [s], [], ctx(year)).before.numerator

    assert toefl(2026, "3.5", date(2026, 2, 1)) == 1 and toefl(2026, "59", date(2026, 1, 20)) == 1
    assert toefl(2025, "59", date(2025, 1, 10)) == 1 and toefl(2025, "58", date(2025, 1, 10)) == 0
    assert toefl(2025, "3.5", date(2025, 1, 10)) == 0

    def program(year, track):
        people = roster(*(student(f"s{i:02}", admission_term=f"{year}-1", admission_date=date(year, 3, 2))
                          for i in range(20)))
        out = compute_lang_new(people, [], [LangClaimIn("s00", 5, completed_on=date(year - 5, 1, 1)),
                                            LangClaimIn("s01", 5, completed_on=date(year, 1, 1))], ctx(year, track))
        return [r.claim_status for r in out.rows if r.claim_code]

    assert program(2026, "monitoring") == ["completion_out", "counted"]
    assert program(2025, "monitoring") == program(2025, "new") == ["not_this_year"] * 2
    assert program(2025, "survey") == ["counted", "over_cap"]  # 5% of 20 = 1; no 2-year period

    def illegal(year):
        c = ctx(year, enrolled_foreign_count=500, illegal_stay_count_official=10)
        return compute_illegal_stay([], roster(student("a")), c, dropout_passed=True).before.judgment

    assert (illegal(2026), illegal(2025)) == ("met", "not_met")
