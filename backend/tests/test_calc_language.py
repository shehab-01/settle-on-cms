"""WO-06 공인 언어능력 — 신입, 재학.

The WO §9 acceptance cases (TC-06~07) are in test_tc_wo.py; see docs/ieqas-test-cases.md.
"""

import dataclasses
from datetime import date
from decimal import Decimal

import pytest

from ieqas.calc.language import (
    LangClaimIn,
    LanguageScoreIn,
    cell_name,
    compute_lang_enrolled,
    compute_lang_new,
    enrolled_population,
    new_population,
)
from ieqas.rules.engine import RuleSet
from tests.builders import ctx, roster, student

EN = "영어트랙"
ARTS = "한국어 예체능"


def fresh(no: str, **kw):
    """A 2026-1 신입 student (admitted 2026-03-01)."""
    kw.setdefault("admission_term", "2026-1")
    kw.setdefault("admission_date", date(2026, 3, 1))
    return student(no, **kw)


def sc(no: str, family: str, score: str | None = None, grade: str | None = None, on: date = date(2025, 12, 1),
       row: int = 1) -> LanguageScoreIn:
    return LanguageScoreIn(row, no, family, Decimal(score) if score is not None else None, grade, on)


def topik(no: str, level: int, on: date = date(2025, 12, 1)) -> LanguageScoreIn:
    return sc(no, "TOPIK", grade=f"{level}급", on=on)


def test_cell_names_follow_the_form_order() -> None:
    assert [cell_name(c, col) for c in ("topik", "english", "country", "other") for col in ("degree", "grad")] == [
        f"n{i}" for i in range(1, 9)]


@pytest.mark.parametrize(
    ("grade", "met"),
    [("4급", 1), ("4", 1), ("4.0", 1), ("4등급", 1), ("5급(195점)", 1), ("3급 (125점)", 0), ("2급(145점)", 0), ("156", 0),
     ("120점", 0), ("7급", 0)],
)
def test_topik_grade_text_with_points(grade: str, met: int) -> None:
    out = compute_lang_enrolled(roster(student("a")), [sc("a", "TOPIK", grade=grade)], [], ctx("monitoring", "univ4"))
    assert out.before.numerator == met


# ───────────── 신입 ─────────────


def test_lang_new_new_population() -> None:
    s = roster(
        fresh("a"), fresh("b", admission_term="2025-2", admission_date=date(2025, 9, 1)),
        fresh("c", admission_kind="편입"), fresh("d", admission_kind="재입학"),
        student("e"),  # 2024-1 → not 신입
        fresh("f", program_level="석사"), fresh("g", program_level="전문기술석사"),
        fresh("h", admission_term="2026년도 1학기"),
    )
    assert new_population(s, ctx("monitoring", "univ4")) == {"a": "degree", "b": "degree", "c": "degree",
                                                             "f": "grad", "h": "degree"}
    assert new_population(s, ctx("monitoring", "grad_univ")) == {"f": "degree"}
    assert new_population(roster(fresh("p", program_level="전문기술석사"), fresh("q", program_level="전문학사")),
                          ctx("monitoring", "college")) == {"q": "degree"}


@pytest.mark.parametrize(
    ("school_type", "level", "entry", "grade", "met"),
    [("univ4", "학부", "한국어 비예체능", 3, True), ("univ4", "학부", "한국어 비예체능", 2, False),
     ("univ4", "학부", ARTS, 2, True), ("college", "전문학사", "한국어 비예체능", 2, True),
     ("college", "전문학사", "한국어 비예체능", 1, False)],
)
def test_lang_new_topik_minimum(school_type: str, level: str, entry: str, grade: int, met: bool) -> None:
    out = compute_lang_new(roster(fresh("a", program_level=level, entry_track=entry)), [topik("a", grade)], [],
                           ctx("monitoring", school_type))
    assert out.before.cells["n1"] == int(met)


def test_lang_new_score_must_be_taken_by_admission() -> None:
    s = roster(fresh("a"), fresh("b"))
    out = compute_lang_new(s, [topik("a", 4, date(2026, 3, 1)), topik("b", 4, date(2026, 3, 2))], [], ctx())
    assert out.before.cells["n1"] == 1
    assert any("기준일 2026-03-01 이후" in n for n in out.rows[1].notes)


@pytest.mark.parametrize(
    ("family", "score", "grade", "on", "met"),
    [("TOEFL_PBT", "530", None, date(2025, 12, 1), True), ("TOEFL_PBT", "529", None, date(2025, 12, 1), False),
     ("TOEFL_CBT", "197", None, date(2025, 12, 1), True), ("TOEFL_IBT", "59", None, date(2026, 1, 20), True),
     ("TOEFL_IBT", "58", None, date(2026, 1, 20), False), ("TOEFL_IBT", "59", None, date(2026, 1, 21), False),
     ("TOEFL_IBT", "3.5", None, date(2026, 1, 21), True), ("TOEFL_IBT", "3", None, date(2026, 1, 21), False),
     ("TOEFL_IBT", "3.5", None, date(2026, 1, 20), False),  # 구 기준 day, 신 기준 score
     ("TOEFL_IBT", "3.5", None, None, True), ("TOEFL_IBT", "3", None, None, False),  # no 응시일: up to 6 is 신 기준
     ("TOEFL_IBT", "59", None, None, True), ("TOEFL_IBT", "58", None, None, False),
     ("TOEFL_IBT", "6", None, None, True), ("TOEFL_IBT", "6.5", None, None, False), ("IELTS", "7", None, None, False),
     ("IELTS", "5.5", None, date(2025, 12, 1), True), ("IELTS", "5", None, date(2025, 12, 1), False),
     ("TEPS", "600", None, date(2025, 12, 1), True), ("NEW_TEPS", "202", None, date(2025, 12, 1), True),
     ("NEW_TEPS", "201", None, date(2025, 12, 1), False), ("CEFR", None, "B2", date(2025, 12, 1), True),
     ("CEFR", None, "c1", date(2025, 12, 1), True), ("CEFR", None, "B1", date(2025, 12, 1), False)],
)
def test_lang_new_english_track_scores(family: str, score: str | None, grade: str | None, on: date | None,
                                         met: bool) -> None:
    out = compute_lang_new(roster(fresh("a", entry_track=EN)), [sc("a", family, score, grade, on)], [], ctx())
    assert out.before.cells["n3"] == int(met)


def test_ibt_scores_that_do_not_fit_their_test_date_are_flagged_and_counted() -> None:
    s = roster(*(fresh(n, entry_track=EN) for n in "abcd"), fresh("k"))
    scores = [sc("a", "TOEFL_IBT", "59", on=date(2026, 2, 1)), sc("b", "TOEFL_IBT", "3.5", on=date(2026, 1, 20)),
              sc("c", "TOEFL_IBT", "80", on=date(2025, 12, 1)), sc("d", "TOEFL_IBT", "4", on=None),
              sc("k", "TOEFL_IBT", "80", on=date(2026, 2, 1))]  # 한국어트랙: the score does not matter
    out = compute_lang_new(s, scores, [], ctx())
    assert out.before.cells["n3"] == 2  # c and d
    notes = {r.student_no: r.notes for r in out.rows}
    assert notes["a"] == ["TOEFL_IBT 59: 점수 체계 확인 필요 (응시일 2026-02-01의 기준은 3.5점 이상)"]
    assert notes["b"] == ["TOEFL_IBT 3.5: 점수 체계 확인 필요 (응시일 2026-01-20의 기준은 59점 이상)"]
    assert notes["c"] == [] and "입학 전 응시인지 확인 필요" in notes["d"][0]
    assert out.after.warnings == ["점수 체계 확인 필요 2건: TOEFL iBT 응시일과 점수 체계가 맞지 않아 반영하지 않았습니다",
                                  "응시일이 없는 TOEFL iBT 1건은 점수로 기준을 골랐습니다. 입학 전 응시인지 확인하세요"]
    enrolled = compute_lang_enrolled(s, scores, [], ctx())
    assert enrolled.before.cells["n3"] == 2 and enrolled.after.warnings == out.after.warnings


def test_a_year_closed_with_two_new_teps_rules_keeps_its_choice() -> None:
    c = ctx()
    now = c.rules.get("LANG_EN_SCORE", variant="NEW_TEPS")
    old = [dataclasses.replace(now, param="form_326", value=Decimal(326)), dataclasses.replace(now, param="table_202")]
    rules = [r for r in c.rules.rules if r is not now] + old
    s, scores = roster(fresh("a", entry_track=EN)), [sc("a", "NEW_TEPS", "250")]
    for basis, met in (("form_326", 0), ("table_202", 1)):
        closed = dataclasses.replace(c, new_teps_basis=basis, rules=RuleSet(
            rules, track=c.rules.track, school_type=c.rules.school_type, course_type="degree", year=2026))
        assert compute_lang_new(s, scores, [], closed).before.cells["n3"] == met


def test_lang_new_track_priority_and_korean_track_ignores_english() -> None:
    s = roster(fresh("en", entry_track=EN), fresh("en_topik", entry_track=EN), fresh("ko"))
    scores = [sc("en", "TOEFL_PBT", "550"), topik("en", 5), topik("en_topik", 3), sc("ko", "IELTS", "7")]
    out = compute_lang_new(s, scores, [], ctx())
    assert out.before.cells == {"n1": 1, "n2": 0, "n3": 1, "n4": 0, "d1": 3, "d2": 0}
    assert [r.met_by for r in out.rows] == ["english", "topik", None]
    assert "IELTS 7: 한국어트랙은 TOPIK만 인정" in out.rows[2].notes


def test_lang_new_claims_columns_and_cap() -> None:
    # 20 students (18 degree, 2 grad); none meets by test. Cap 10% of 20 = 2 students with code ⑤.
    s = roster(*(fresh(f"s{i:02d}", program_level="석사" if i >= 18 else "학부", english_country=i == 0)
                 for i in range(20)))
    claims = [LangClaimIn("s00", 9), LangClaimIn("s01", 1), LangClaimIn("s19", 3),
              LangClaimIn("s05", 5), LangClaimIn("s03", 5), LangClaimIn("s04", 5), LangClaimIn("s18", 5),
              LangClaimIn("s06", 2, status="rejected"), LangClaimIn("zz", 1)]
    out = compute_lang_new(s, [], claims, ctx("monitoring"))
    assert out.before.ratio == Decimal("0.00")
    # ⑤ kept in student-number order: s03, s04 → s05, s18 over the cap.
    assert out.after.cells == {"n1": 0, "n2": 0, "n3": 0, "n4": 0, "n5": 1, "n6": 0, "n7": 3, "n8": 1,
                               "d1": 18, "d2": 2}
    assert out.after.ratio == Decimal("25.00")
    assert out.after.detail["cap"] == {"code": 5, "percent": "10", "limit": 2, "used": 2, "dropped": 2,
                                       "status": "미확정(U-11)"}
    assert any("상한(2명)" in w for w in out.after.warnings)
    assert any("대상 명단에 없는 소명 1명" in w for w in out.after.warnings)


def test_lang_new_survey_cap_is_five_percent() -> None:
    s = roster(*(fresh(f"s{i:02d}") for i in range(40)))
    out = compute_lang_new(s, [], [LangClaimIn(f"s{i:02d}", 5) for i in range(5)], ctx("survey"))
    assert out.after.detail["cap"]["limit"] == 2
    assert out.after.cells["n7"] == 2


def test_lang_new_claim_for_met_student_is_not_double_counted() -> None:
    s = roster(fresh("a"), fresh("b"))
    out = compute_lang_new(s, [topik("a", 3)], [LangClaimIn("a", 1)], ctx())
    assert out.after.cells["n1"] == 1 and out.after.cells["n7"] == 0
    assert "이미 충족: 소명 코드 1 미반영" in out.rows[0].notes


def test_lang_new_denominator_override() -> None:
    s = roster(*(fresh(f"s{i}") for i in range(4)))
    out = compute_lang_new(s, [topik("s0", 3), topik("s1", 3)], [], ctx(new_foreign_override_degree=5))
    assert out.before.cells["d1"] == 5
    assert out.before.ratio == Decimal("40.00")
    assert any("직접 입력값(5)이 명단 인원(4)" in w for w in out.before.warnings)


def test_lang_new_ratio_tie_and_judgments() -> None:
    s = roster(*(fresh(f"s{i:03d}") for i in range(800)))
    scores = [topik(f"s{i:03d}", 3) for i in range(337)]
    out = compute_lang_new(s, scores, [], ctx("monitoring"))
    assert out.before.ratio == Decimal("42.13")  # 42.125
    assert out.before.judgment == "met"
    assert compute_lang_new(s, scores[:119], [], ctx("survey")).before.judgment == "poor"  # 14.875 → 14.88
    assert compute_lang_new(s, scores[:120], [], ctx("survey")).before.judgment == "not_poor"  # 15.00


def test_lang_new_empty_population() -> None:
    # Roster uploaded but nobody is a 2025-2/2026-1 신입: 산출 불가 counts as not met (default 12).
    out = compute_lang_new(roster(student("old")), [topik("old", 4)], [], ctx("monitoring"))
    assert out.before.status == "not_computable" and out.before.judgment == "not_met"


def test_lang_new_missing_uploads_wait_for_input() -> None:
    no_roster = compute_lang_new({}, [], [], ctx("monitoring"))
    assert (no_roster.after.status, no_roster.after.judgment) == ("missing_input", None)
    assert no_roster.after.warnings == ["학생 기본정보(양식 1) 업로드 필요"]
    no_scores = compute_lang_enrolled(roster(student("a")), [], [], ctx("survey"))
    assert no_scores.before.warnings == ["공인언어능력(양식 2) 업로드 필요"]
    assert no_scores.before.threshold == "15% 미만 부실"


# ───────────── 재학 ─────────────


def test_lang_enrolled_enrolled_population_on_basis_date() -> None:
    s = roster(
        student("a"), student("leave", enrollment_status="휴학", status_changed_on=date(2026, 3, 2)),
        student("left_later", enrollment_status="자퇴", status_changed_on=date(2026, 5, 1)),
        student("back_later", enrollment_status="재학", status_changed_on=date(2026, 4, 2)),
        fresh("new"), fresh("after_basis", admission_date=date(2026, 9, 1), admission_term="2026-2"),
        student("phd", program_level="박사"),
    )
    assert enrolled_population(s, ctx("monitoring", "univ4")) == {"a": "degree", "left_later": "degree",
                                                                  "new": "degree", "phd": "grad"}


def test_lang_enrolled_topik_and_country_columns() -> None:
    s = roster(student("ko4"), student("ko3"), student("arts3", entry_track=ARTS),
               student("en_country", entry_track=EN, english_country=True),
               student("ko_country", english_country=True), student("grad4", program_level="석사"))
    scores = [topik("ko4", 4), topik("ko3", 3), topik("arts3", 3), topik("grad4", 4, date(2026, 4, 1))]
    out = compute_lang_enrolled(s, scores, [], ctx("monitoring", "univ4"))
    assert out.before.cells == {"n1": 2, "n2": 1, "n3": 0, "n4": 0, "n5": 1, "n6": 0, "d1": 5, "d2": 1}
    assert out.before.ratio == Decimal("66.67")


def test_lang_enrolled_score_after_basis_date_not_counted() -> None:
    out = compute_lang_enrolled(roster(student("a")), [topik("a", 5, date(2026, 4, 2))], [], ctx())
    assert out.before.cells["n1"] == 0


def test_lang_enrolled_claims_go_to_other_without_cap() -> None:
    s = roster(*(student(f"s{i:02d}") for i in range(10)))
    claims = [LangClaimIn(f"s{i:02d}", 5) for i in range(6)]  # 재학 ⑤ = 국내학교 졸업, no cap
    out = compute_lang_enrolled(s, [], claims, ctx("monitoring"))
    assert out.after.cells["n7"] == 6
    assert out.after.ratio == Decimal("60.00")
    assert "cap" not in out.after.detail


def test_lang_enrolled_code2_excludes_new_students_only() -> None:
    s = roster(student("old1"), student("old2"), fresh("new1"), fresh("new2"))
    out = compute_lang_enrolled(s, [topik("old1", 4)], [LangClaimIn("new1", 2), LangClaimIn("new2", 2),
                                                        LangClaimIn("old2", 2)], ctx())
    assert out.before.ratio == Decimal("25.00")
    assert out.after.cells["d1"] == 2
    assert out.after.ratio == Decimal("50.00")
    assert out.after.detail["excluded_new"] == ["new1", "new2"]
    assert "신입생이 아니므로 코드 2(신입생 제외) 미반영" in next(r for r in out.rows if r.student_no == "old2").notes


@pytest.mark.parametrize(("met", "track", "judgment"),
                         [(40, "new", "met"), (39, "monitoring", "not_met"), (15, "survey", "not_poor"),
                          (14, "survey", "poor")])
def test_lang_enrolled_thresholds(met: int, track: str, judgment: str) -> None:
    s = roster(*(student(f"s{i:03d}") for i in range(100)))
    out = compute_lang_enrolled(s, [topik(f"s{i:03d}", 4) for i in range(met)], [], ctx(track))
    assert out.after.judgment == judgment
