"""WO-05 법령교육 이수율 — 모수 (기준일 재학생), 이수 인정·중복 제거·산식.

The WO §9 acceptance cases (TC-04~05) are in test_tc_wo.py; see docs/ieqas-test-cases.md.
"""

from datetime import date
from decimal import Decimal

import pytest

from ieqas.calc.law_edu import LawAttendanceIn, LawProgramIn, compute_law_edu, population
from tests.builders import ctx, roster, student

P_OK = LawProgramIn("P1", "한국법령 이해교육 1차", date(2025, 5, 10), 60, True)
P_LATER = LawProgramIn("P2", "한국법령 이해교육 2차", date(2025, 11, 10), 90, True)
P_SHORT = LawProgramIn("P3", "짧은 교육", date(2025, 6, 1), 50, True)
P_NO_TOPIC = LawProgramIn("P4", "생활 법률", date(2025, 6, 2), 120, False)
P_OUTSIDE = LawProgramIn("P5", "기간 밖", date(2026, 3, 5), 60, True)


def att(row: int, no: str, pid: str, completed: bool = True, claim: bool = False) -> LawAttendanceIn:
    return LawAttendanceIn(row, no, pid, completed, claim)


# ───────────── 모수 ─────────────


def _students():
    return roster(
        student("a"),  # 재학 throughout
        student("late", admission_date=date(2025, 9, 1), admission_term="2025-2"),  # admitted after 2025-04-01
        student("grad", enrollment_status="졸업", status_changed_on=date(2026, 2, 20)),  # 재학 on 2025-04-01
        student("leave_old", enrollment_status="휴학", status_changed_on=date(2025, 3, 15)),  # on leave on basis
        student("leave_new", enrollment_status="휴학", status_changed_on=date(2025, 6, 1)),  # left after basis
        student("back", enrollment_status="재학", status_changed_on=date(2025, 5, 1)),  # 복학 after basis
        student("ms", program_level="석사"),
        student("pro", program_level="전문기술석사"),
    )


def test_law_option1_population_univ4() -> None:
    members, leavers, basis, *_ = population(_students(), ctx("monitoring", "univ4", law_basis_option="option1"))
    assert basis == date(2025, 4, 1)
    assert members == ["a", "grad", "leave_new", "ms"]
    assert leavers == []


def test_law_leaver_exclusion_option() -> None:
    members, leavers, *_ = population(
        _students(), ctx("monitoring", "univ4", law_basis_option="option1", law_exclude_leavers=True)
    )
    assert members == ["a", "grad", "ms"]  # graduates are not "leavers"
    assert leavers == ["leave_new"]


def test_law_option2_moves_basis_to_2026_04_01() -> None:
    members, *_ = population(_students(), ctx("monitoring", "univ4", law_basis_option="option2"))
    assert members == ["a", "back", "late", "ms"]


@pytest.mark.parametrize(
    ("school_type", "expected"),
    [("univ4", {"u", "m"}), ("college", {"c"}), ("grad_univ", {"m"})],
)
def test_law_population_by_school_type(school_type: str, expected: set[str]) -> None:
    s = roster(student("u"), student("m", program_level="박사"), student("c", program_level="전문학사"),
               student("p", program_level="전문기술석사"))
    members, *_ = population(s, ctx("monitoring", school_type))
    assert set(members) == expected


# ───────────── 이수 인정·중복 제거·산식 ─────────────


def test_law_dedup_and_qualifying_programs() -> None:
    s = roster(*(student(n) for n in "abcdefg"))
    programs = [P_LATER, P_OK, P_SHORT, P_NO_TOPIC, P_OUTSIDE]
    attendance = [
        att(1, "a", "P2"), att(2, "a", "P1"),  # twice → once, under the earlier program P1
        att(3, "b", "P3"),  # 50 min → not recognised
        att(4, "c", "P4"),  # topic missing
        att(5, "d", "P5"),  # outside the window
        att(6, "e", "P1", completed=False),
        att(7, "f", "P2"),
        att(8, "zz", "P1"),  # not in the population
    ]
    out = compute_law_edu(s, programs, attendance, ctx("monitoring", "univ4"))
    assert out.before.cells == {"enrolled": 7, "participants": 2}
    assert out.before.detail["programs"] == [{"program_id": "P1", "name": P_OK.name, "count": 1},
                                             {"program_id": "P2", "name": P_LATER.name, "count": 1}]
    reasons = {p.program_id: p.reasons for p in out.programs}
    assert reasons["P3"] == ["교육시간 60분 이상 아님"]
    assert reasons["P4"] == ["필수주제(성희롱·성매매·가정폭력 법령) 미포함"]
    assert reasons["P5"] == ["평가 기간 밖"]
    assert out.before.ratio == Decimal("28.57")
    assert "기준일 재학생이 아닌 이수자 1명은 산입하지 않았습니다" in out.before.warnings


def test_law_attendance_rows_say_which_row_counts_and_why_not() -> None:
    """The B-1 세부현황 명단: one line per form (7) row, counted at each stage or with its reason."""
    s = roster(*(student(n) for n in "abcde"))
    attendance = [att(1, "a", "P2"), att(2, "a", "P1"), att(3, "b", "P3"), att(4, "c", "P1", completed=False),
                  att(5, "zz", "P1"), att(6, "d", "P9"), att(7, "e", "P1", claim=True)]
    out = compute_law_edu(s, [P_OK, P_LATER, P_SHORT], attendance, ctx("monitoring", "univ4"))
    rows = {r.row_no: r for r in out.attendance}
    assert [(rows[i].counted_before, rows[i].counted_after) for i in range(1, 8)] == [
        (False, False), (True, True), (False, False), (False, False), (False, False), (False, False), (False, True)]
    assert rows[1].reasons == ["중복 참여: 다른 프로그램에서 1명으로 계산"]  # a counts once, under the earlier P1
    assert rows[3].reasons == ["교육시간 60분 이상 아님"]
    assert rows[4].reasons == ["미이수"]
    assert rows[5].reasons == ["기준일 재학생 아님"]
    assert rows[6].reasons == ["운영현황(양식 9)에 없는 프로그램"]
    assert rows[7].reasons == [] and rows[7].is_claim  # 소명자: counted after only


def test_law_rate_tie_rounds_half_up() -> None:
    s = roster(*(student(f"s{i:03d}") for i in range(800)))
    attendance = [att(i, f"s{i:03d}", "P1") for i in range(337)]
    out = compute_law_edu(s, [P_OK], attendance, ctx("monitoring", "univ4"))
    assert out.before.ratio == Decimal("42.13")  # 42.125


def test_law_claims_only_after() -> None:
    s = roster(*(student(n) for n in "abcde"))
    attendance = [att(1, "a", "P1"), att(2, "b", "P1"), att(3, "c", "P1", claim=True)]
    out = compute_law_edu(s, [P_OK], attendance, ctx("monitoring", "univ4"))
    assert (out.before.ratio, out.after.ratio) == (Decimal("40.00"), Decimal("60.00"))
    assert (out.before.judgment, out.after.judgment) == ("not_met", "met")


def test_law_no_qualifying_session_fails_monitoring() -> None:
    s = roster(*(student(n) for n in "ab"))
    out = compute_law_edu(s, [P_SHORT], [att(1, "a", "P3"), att(2, "b", "P3")], ctx("monitoring", "univ4"))
    assert out.before.ratio == Decimal("0.00")
    assert out.before.judgment == "not_met"
    assert any("인정 요건" in w for w in out.before.warnings)


@pytest.mark.parametrize(("attended", "track", "judgment"),
                         [(60, "monitoring", "met"), (59, "new", "not_met"), (40, "survey", "not_poor"),
                          (39, "survey", "poor")])
def test_law_thresholds(attended: int, track: str, judgment: str) -> None:
    s = roster(*(student(f"s{i:03d}") for i in range(100)))
    out = compute_law_edu(s, [P_OK], [att(i, f"s{i:03d}", "P1") for i in range(attended)], ctx(track, "univ4"))
    assert out.after.judgment == judgment


def test_law_empty_population_is_not_computable() -> None:
    s = roster(student("late", admission_date=date(2025, 9, 1), admission_term="2025-2"))  # not 재학 on 2025-04-01
    out = compute_law_edu(s, [P_OK], [], ctx("survey", "univ4"))
    assert out.before.status == "not_computable"
    assert out.before.judgment == "poor"


def test_law_missing_uploads_wait_for_input() -> None:
    no_roster = compute_law_edu({}, [P_OK], [], ctx("monitoring"))
    assert (no_roster.after.status, no_roster.after.judgment) == ("missing_input", None)
    no_forms = compute_law_edu(roster(student("a")), [], [], ctx("monitoring"))
    assert no_forms.before.warnings == ["법령교육 운영현황(양식 9)·이수 명단(양식 7) 업로드 필요"]


def test_law_warns_about_students_read_as_on_leave_by_a_later_return() -> None:
    out = compute_law_edu(_students(), [P_OK], [att(1, "a", "P1")],
                          ctx("monitoring", "univ4", law_basis_option="option1"))
    found = [w for w in out.after.warnings if "복학일" in w]
    assert len(found) == 1 and "재학생 1명" in found[0] and "2025-04-01" in found[0] and found[0].endswith("학번 back")
    out = compute_law_edu(_students(), [P_OK], [att(1, "a", "P1")],
                          ctx("monitoring", "univ4", law_basis_option="option2"))
    assert not [w for w in out.after.warnings if "복학일" in w]  # back by 2026-04-01
