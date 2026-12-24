"""WO-R4: 사전평가 점수 of 언어 소명 ③ against the rule; below it is shown, never blocked. WO-R3: where the 법령 소명
of the three 사유 goes in the B-1 table is a rule."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from ieqas.calc.language import LangClaimIn, compute_lang_enrolled, compute_lang_new, pretest_rule
from ieqas.calc.law_edu import DIRECT, LawAttendanceIn, LawProgramIn, compute_law_edu
from tests.builders import ctx, roster, student

ARTS, GENERAL = "한국어 예체능", "한국어 비예체능"


@pytest.mark.parametrize(("indicator", "school", "track", "minimum"), [
    ("lang_new", "univ4", GENERAL, 61), ("lang_new", "grad_univ", GENERAL, 61), ("lang_new", "univ4", ARTS, 41),
    ("lang_new", "college", GENERAL, 41), ("lang_new", "college", ARTS, 41),
    ("lang_enrolled", "univ4", GENERAL, 81), ("lang_enrolled", "grad_univ", GENERAL, 81),
    ("lang_enrolled", "univ4", ARTS, 61), ("lang_enrolled", "college", GENERAL, 61),
    ("lang_enrolled", "college", ARTS, 61),
])
def test_minimum_by_school_and_track(indicator, school, track, minimum) -> None:
    rule = pretest_rule(indicator, student("s", entry_track=track), ctx("monitoring", school).rules)
    assert rule.value == minimum and rule.holds(Decimal(minimum)) and not rule.holds(Decimal(minimum) - Decimal("0.01"))


def fresh(no):
    return student(no, admission_kind="신입", admission_term="2026-1", admission_date=date(2026, 3, 2),
                   entry_track=GENERAL)


def new_rows(*claims):
    out = compute_lang_new(roster(fresh("a"), fresh("b")), [], list(claims), ctx())
    return out, {r.student_no: r for r in out.rows}


def test_below_the_minimum_is_shown_but_still_counts() -> None:
    out, rows = new_rows(LangClaimIn("a", 3, pretest_score=Decimal("60.5")), LangClaimIn("b", 3, pretest_score=Decimal(61)))
    assert rows["a"].pretest_below and "사전평가 60.5점: 기준 미달 (61점 이상)" in rows["a"].notes
    assert not rows["b"].pretest_below and rows["b"].pretest_min == 61
    assert {r.claim_status for r in rows.values()} == {"counted"} and out.after.detail["claims"]["counted"] == 2
    assert any("기준에 못 미치는 소명이 1명" in w for w in out.after.warnings) and not out.before.warnings


def test_no_score_or_another_code_is_not_checked() -> None:
    _, rows = new_rows(LangClaimIn("a", 3), LangClaimIn("b", 6, pretest_score=Decimal(1)))
    assert not any(r.pretest_below or r.pretest_score is not None for r in rows.values())


def test_enrolled_uses_its_own_minimum() -> None:
    s = student("e", admission_kind="신입", admission_term="2024-1", admission_date=date(2024, 3, 2), entry_track=GENERAL)
    row = compute_lang_enrolled(roster(s), [], [LangClaimIn("e", 3, pretest_score=Decimal(80))], ctx()).rows[0]
    assert row.pretest_below and row.pretest_min == 81 and row.claim_status == "counted"


def law(placement: str, *, qualifying: bool = True):
    c = ctx("monitoring", "univ4")
    rules = [replace(r, value_text=placement) if r.indicator == "LAW_DIRECT_PLACEMENT" else r for r in c.rules.rules]
    c = replace(c, rules=replace(c.rules, rules=rules, _cache={}))
    minutes = 60 if qualifying else 10
    programs = [LawProgramIn("P2", "2차", date(2025, 11, 1), minutes, True),
                LawProgramIn("P1", "1차", date(2025, 10, 1), minutes, True)]
    rows = [LawAttendanceIn(1, "a", "P1", True),
            LawAttendanceIn(2, "b", "", True, True, True, 2, has_row=False)]
    return compute_law_edu(roster(student("a"), student("b"), student("c")), programs, rows, c).after


def counts(value) -> dict:
    return {p["program_id"]: p["count"] for p in value.detail["programs"]}


def test_placement_moves_the_line_not_the_result() -> None:
    line, program = law("line"), law("program")
    assert counts(line) == {"P1": 1, DIRECT: 1} and line.detail["direct_program"] is None
    assert counts(program) == {"P1": 2} and program.detail["direct_program"] == "P1"
    assert line.numerator == program.numerator == 2 and line.ratio == program.ratio
    assert line.detail["direct_claims"] == program.detail["direct_claims"] == 1


def test_without_a_qualifying_program_the_line_stays() -> None:
    assert counts(law("program", qualifying=False)) == {DIRECT: 1}
