"""WO-08 소명 module: 소명 changes only the 소명 후 value; evidence; 재학 ① 일정기준; 중도탈락 소명자 (D-02·D-03)."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from ieqas.calc.common import NOTE_NEEDS_EVIDENCE, NOTE_NO_EVIDENCE_SKIPPED
from ieqas.calc.dropout import DropoutClaimIn, DropoutDisclosureIn, compute_dropout
from ieqas.calc.language import (
    CLAIM_ALREADY_MET,
    CLAIM_COUNTED,
    CLAIM_NO_EVIDENCE,
    CLAIM_REQUIREMENT_NOT_MET,
    AttendanceIn,
    LangClaimIn,
    LanguageScoreIn,
    compute_lang_enrolled,
    compute_lang_new,
    topik_level,
)
from ieqas.calc.law_edu import LawAttendanceIn, LawProgramIn, compute_law_edu
from ieqas.calc.tuition import DomesticIn, TuitionRecordIn, compute_tuition
from ieqas.calc.types import CalcContext
from tests.builders import ctx, roster, student

ARTS = "한국어 예체능"


def with_rule(c: CalcContext, indicator: str, **changes) -> CalcContext:
    rules = [replace(r, **changes) if r.indicator == indicator else r for r in c.rules.rules]
    return replace(c, rules=replace(c.rules, rules=rules, _cache={}))


def evidence_required(c: CalcContext) -> CalcContext:
    """The setting that keeps a 소명 without 증빙 out of 소명 후."""
    return with_rule(c, "CLAIM_WITHOUT_EVIDENCE", value_text="skip")


def fresh(no: str, **kw):
    return student(no, admission_term="2026-1", admission_date=date(2026, 3, 1), **kw)


def topik(no: str, grade: str | None = None, points: str | None = None, on: date = date(2025, 12, 1)):
    return LanguageScoreIn(1, no, "TOPIK", Decimal(points) if points else None, grade, on)


# ───────────── 소명 전 stays, 소명 후 moves (WO-08 완료 기준) ─────────────


def test_registering_a_claim_changes_only_the_after_value() -> None:
    c = ctx("monitoring")
    students = roster(*(fresh(f"N{i}") for i in range(10)))
    scores = [topik(f"N{i}", "3급") for i in range(4)]
    without = compute_lang_new(students, scores, [], c)
    with_claims = compute_lang_new(students, scores, [LangClaimIn("N8", 6), LangClaimIn("N9", 10)], c)
    assert without.before.ratio == with_claims.before.ratio == Decimal("40.00")
    assert without.before.cells == with_claims.before.cells
    assert without.after.ratio == Decimal("40.00")
    assert with_claims.after.ratio == Decimal("60.00")
    statuses = {r.student_no: r.claim_status for r in with_claims.rows if r.claim_code}
    assert statuses == {"N8": CLAIM_COUNTED, "N9": CLAIM_COUNTED}


def test_claim_on_a_student_who_already_meets_the_level_is_not_used() -> None:
    out = compute_lang_new(roster(fresh("N1"), fresh("N2")), [topik("N1", "3급")], [LangClaimIn("N1", 6)], ctx())
    row = next(r for r in out.rows if r.student_no == "N1")
    assert row.claim_status == CLAIM_ALREADY_MET and row.counted_after == "topik"
    assert out.after.detail["claims"] == {"total": 1, "counted": 0, "no_evidence": 0, "pending": 0}


# ───────────── evidence ─────────────


def test_claim_without_evidence_counts_but_is_pending_by_default() -> None:
    out = compute_lang_new(roster(fresh("N1"), fresh("N2")), [], [LangClaimIn("N1", 6), LangClaimIn("N2", 6, has_evidence=True)],
                           ctx())
    assert out.after.ratio == Decimal("100.00")
    rows = {r.student_no: r for r in out.rows}
    assert NOTE_NEEDS_EVIDENCE in rows["N1"].notes and NOTE_NEEDS_EVIDENCE not in rows["N2"].notes
    assert out.after.detail["claims"] == {"total": 2, "counted": 2, "no_evidence": 1, "pending": 1}


def test_evidence_required_drops_claims_without_evidence() -> None:
    c = evidence_required(ctx())
    out = compute_lang_new(roster(fresh("N1"), fresh("N2")), [], [LangClaimIn("N1", 6), LangClaimIn("N2", 6, has_evidence=True)],
                           c)
    rows = {r.student_no: r for r in out.rows}
    assert rows["N1"].claim_status == CLAIM_NO_EVIDENCE and NOTE_NO_EVIDENCE_SKIPPED in rows["N1"].notes
    assert rows["N2"].claim_status == CLAIM_COUNTED
    assert out.after.ratio == Decimal("50.00") and out.before.ratio == Decimal("0.00")


def test_evidence_required_applies_to_tuition_and_law_claims() -> None:
    students = roster(student("S1"), student("S2"))
    records = [TuitionRecordIn(1, "S1", "2025-2", 4_000_000, date(2025, 8, 1), refunded=False),
               TuitionRecordIn(2, "S2", "2025-2", 4_000_000, date(2025, 8, 1), is_claim=True, refunded=False)]
    domestic = [DomesticIn("2025-2", 10, 30_000_000, 0), DomesticIn("2026-1", 10, 30_000_000, 0)]
    loose = compute_tuition(records, students, domestic, ctx())
    strict = compute_tuition(records, students, domestic, evidence_required(ctx()))
    proven = compute_tuition([records[0], replace(records[1], claim_evidence=True)], students, domestic,
                             evidence_required(ctx()))
    assert loose.after.numerator != loose.before.numerator  # the 소명자 row is added after 소명
    assert strict.after.ratio == strict.before.ratio
    assert proven.after.ratio == loose.after.ratio
    assert loose.after.detail["claims"]["pending"] == 1 and proven.after.detail["claims"]["pending"] == 0
    assert strict.after.detail["claims"] == {"total": 1, "counted": 0, "no_evidence": 1, "pending": 1}

    law_students = roster(student("L1", admission_term="2024-1"), student("L2", admission_term="2024-1"))
    programs = [LawProgramIn("P1", "법령교육", date(2025, 5, 1), 60, True)]
    attendance = [LawAttendanceIn(1, "L1", "P1", True), LawAttendanceIn(2, "L2", "P1", True, is_claim=True)]
    law_loose = compute_law_edu(law_students, programs, attendance, ctx())
    law_strict = compute_law_edu(law_students, programs, attendance, evidence_required(ctx()))
    assert (law_loose.before.ratio, law_loose.after.ratio) == (Decimal("50.00"), Decimal("100.00"))
    assert law_strict.after.ratio == Decimal("50.00")
    assert law_loose.after.detail["claims"] == {"total": 1, "counted": 1, "no_evidence": 1, "pending": 1}


def test_evidence_setting_per_claim_type() -> None:
    """WO-R1: which 소명 유형 need 증빙 is a setting; the others count without the "증빙 필요" mark, even with skip."""
    claims = [LangClaimIn("N1", 6), LangClaimIn("N2", 10)]
    students = roster(fresh("N1"), fresh("N2"))
    for value, needing in (("all", {"N1", "N2"}), ("6", {"N1"}), ("none", set())):
        c = with_rule(ctx(), "CLAIM_EVIDENCE_REQUIRED", value_text=value)
        out = compute_lang_new(students, [], claims, c)
        assert {r.student_no for r in out.rows if r.needs_evidence} == needing
        assert out.after.ratio == Decimal("100.00") and out.after.detail["claims"]["no_evidence"] == len(needing)
        strict = compute_lang_new(students, [], claims, evidence_required(c))
        assert {r.student_no for r in strict.rows if r.claim_status == CLAIM_NO_EVIDENCE} == needing
        assert strict.after.detail["claims"]["no_evidence"] == len(needing)


def test_a_tuition_claim_that_cannot_count_does_not_ask_for_evidence() -> None:
    records = [TuitionRecordIn(1, "S1", "2025-2", None, date(2025, 8, 1), is_claim=True, refunded=False),
               TuitionRecordIn(2, "S2", "2025-2", 4_000_000, date(2025, 8, 1), is_claim=True, refunded=False)]
    out = compute_tuition(records, roster(student("S1"), student("S2")), [DomesticIn("2025-2", 10, 30_000_000, 0)], ctx())
    assert {r.student_no: r.needs_evidence for r in out.rows} == {"S1": False, "S2": True}


def test_law_claim_status_says_why_a_claim_did_not_count() -> None:
    students = roster(*(student(no, admission_term="2024-1") for no in ("A", "B", "C", "D", "E")))
    programs = [LawProgramIn("P1", "법령교육", date(2025, 5, 1), 60, True),
                LawProgramIn("P2", "짧은 교육", date(2025, 5, 2), 10, True)]
    attendance = [
        LawAttendanceIn(1, "A", "P1", True, is_claim=True),   # counted by the claim
        LawAttendanceIn(2, "B", "P1", True),                  # already counted before 소명
        LawAttendanceIn(3, "B", "P1", True, is_claim=True),
        LawAttendanceIn(4, "C", "P1", False, is_claim=True),  # not completed
        LawAttendanceIn(5, "D", "P2", True, is_claim=True),   # program too short
        LawAttendanceIn(6, "X", "P1", True, is_claim=True),   # not enrolled
        LawAttendanceIn(7, "E", "P9", True, is_claim=True),   # unknown program
    ]
    status = compute_law_edu(students, programs, attendance, ctx()).after.detail["claim_status"]
    assert {no: s["status"] for no, s in status.items()} == {
        "A": "counted", "B": "already_met", "C": "not_counted", "D": "not_counted", "E": "not_counted", "X": "outside"}
    assert "이수 여부" in status["C"]["note"] and "양식 9" in status["E"]["note"]
    assert status["D"]["note"].startswith("인정 요건을 갖추지 못한 교육: ")


# ───────────── 재학 소명 ① 일정기준 충족 (E-05) ─────────────


def enrolled_case(scores, attendance, claims, **student_kw):
    students = roster(student("E1", **student_kw), student("E2"))
    return compute_lang_enrolled(students, scores, claims, ctx(), attendance)


def test_claim1_counts_when_score_attendance_and_gpa_meet_the_rule() -> None:
    # 4급 cut 150점 × 90% = 135점.
    out = enrolled_case([topik("E1", points="135")], {"E1": AttendanceIn("E1", Decimal("90"), Decimal("2.0"))},
                        [LangClaimIn("E1", 1)])
    row = next(r for r in out.rows if r.student_no == "E1")
    assert row.claim_status == CLAIM_COUNTED and row.counted_after == "other"
    assert any(n.startswith("코드 1 요건 충족") for n in row.notes)
    assert out.after.ratio == Decimal("50.00") and out.before.ratio == Decimal("0.00")


@pytest.mark.parametrize(
    ("points", "rate", "gpa", "letter", "reason"),
    [
        ("134", "95", "3.0", None, "TOPIK 134점"),
        ("140", "89.99", "3.0", None, "출석 89.99%"),
        ("140", "95", "1.99", None, "평균학점 1.99"),
        ("140", "95", None, "D+", "평균학점 D+"),
    ],
)
def test_claim1_fails_on_any_criterion(points, rate, gpa, letter, reason) -> None:
    record = AttendanceIn("E1", Decimal(rate), Decimal(gpa) if gpa else None, letter)
    out = enrolled_case([topik("E1", points=points)], {"E1": record}, [LangClaimIn("E1", 1)])
    row = next(r for r in out.rows if r.student_no == "E1")
    assert row.claim_status == CLAIM_REQUIREMENT_NOT_MET and row.counted_after is None
    assert reason in row.notes[-1]
    assert out.after.ratio == Decimal("0.00")


def test_claim1_letter_grade_and_arts_level() -> None:
    # 예체능: 3급 cut 120점 × 90% = 108점; C+ is above C.
    out = enrolled_case([topik("E1", points="108")], {"E1": AttendanceIn("E1", Decimal("91"), None, "C+")},
                        [LangClaimIn("E1", 1)], entry_track=ARTS)
    assert next(r for r in out.rows if r.student_no == "E1").claim_status == CLAIM_COUNTED


def test_claim1_without_data_counts_with_a_check_note() -> None:
    out = enrolled_case([], {}, [LangClaimIn("E1", 1)])
    row = next(r for r in out.rows if r.student_no == "E1")
    assert row.claim_status == CLAIM_COUNTED
    assert any("요건 확인 불가" in n and "출석률 없음" in n for n in row.notes)


def test_students_meeting_claim1_without_a_claim_are_candidates() -> None:
    out = enrolled_case([topik("E1", points="140")], {"E1": AttendanceIn("E1", Decimal("95"), Decimal("3.1"))}, [])
    assert out.after.detail["claim1_candidates"] == ["E1"]
    assert out.after.ratio == Decimal("0.00")  # a candidate is not counted until the school claims it


def test_topik_points_without_a_grade_are_read_as_topik_ii() -> None:
    rules = ctx().rules
    assert topik_level(topik("X", points="4"), rules) == 4  # a small number is a 급
    assert topik_level(topik("X", points="160"), rules) == 4
    assert topik_level(topik("X", points="230"), rules) == 6
    assert topik_level(topik("X", points="110"), rules) is None
    out = enrolled_case([topik("E1", points="160")], {}, [])
    assert next(r for r in out.rows if r.student_no == "E1").met_by == "topik"


# ───────────── 중도탈락 소명자 (C-1, D-02·D-03) ─────────────

WINDOW_DROP = date(2025, 9, 1)


def dropout_students():
    return roster(
        student("D1", enrollment_status="자퇴", status_changed_on=WINDOW_DROP),
        student("D2", enrollment_status="제적", status_changed_on=WINDOW_DROP),
        student("D3", enrollment_status="자퇴", status_changed_on=WINDOW_DROP),
        student("K1"),
    )


def test_dropout_claims_come_off_the_disclosed_dropouts() -> None:
    disclosure = DropoutDisclosureIn(enrolled=100, dropped=8)
    claims = [DropoutClaimIn("D1", 1, "2025-1"), DropoutClaimIn("D2", 2, "2025-2", has_evidence=True)]
    out = compute_dropout(disclosure, dropout_students(), ctx(total_foreign_count=100), claims)
    assert (out.before.numerator, out.before.denominator, out.before.ratio) == (8, 100, Decimal("8.00"))
    assert (out.after.numerator, out.after.denominator, out.after.ratio) == (6, 100, Decimal("6.00"))
    assert out.after.detail["claim_source"] == "list"
    assert out.after.detail["claims"] == {"total": 2, "counted": 2, "no_evidence": 1, "pending": 1}


def test_illegal_stayer_comes_off_only_with_code_1() -> None:
    disclosure = DropoutDisclosureIn(enrolled=100, dropped=8)
    claims = [DropoutClaimIn("D1", 2), DropoutClaimIn("D2", 1)]
    out = compute_dropout(disclosure, dropout_students(), ctx(total_foreign_count=100), claims,
                          illegal=frozenset({"D1", "D2"}))
    rows = {r.student_no: r for r in out.rows}
    assert not rows["D1"].counted and "불법체류" in rows["D1"].notes[0]
    assert rows["D2"].counted
    assert out.after.numerator == 7


def test_claim_for_a_student_who_did_not_drop_out_is_not_counted() -> None:
    out = compute_dropout(DropoutDisclosureIn(100, 8), dropout_students(), ctx(total_foreign_count=100),
                          [DropoutClaimIn("K1", 1), DropoutClaimIn("ZZ9", 3), DropoutClaimIn("D3", 1),
                           DropoutClaimIn("D3", 2)])
    rows = out.rows
    assert [r.counted for r in rows] == [False, True, True, False]
    assert "자퇴·제적 학생이 아닙니다" in rows[0].notes[0]
    assert "양식 1" in rows[1].notes[0]
    assert "한 번만" in rows[3].notes[0]
    assert out.after.numerator == 6


def test_manual_claimed_values_win_over_the_list() -> None:
    disclosure = DropoutDisclosureIn(enrolled=100, dropped=8, claimed_enrolled=98, claimed_dropped=5)
    out = compute_dropout(disclosure, dropout_students(), ctx(total_foreign_count=100), [DropoutClaimIn("D1", 1)])
    assert (out.after.numerator, out.after.denominator) == (5, 98)
    assert out.after.detail["claim_source"] == "manual" and out.after.detail["list_dropped"] == 7
    assert any("직접 입력한" in w for w in out.after.warnings)


def test_evidence_required_for_dropout_claims() -> None:
    c = evidence_required(ctx(total_foreign_count=100))
    out = compute_dropout(DropoutDisclosureIn(100, 8), dropout_students(), c,
                          [DropoutClaimIn("D1", 1), DropoutClaimIn("D2", 1, has_evidence=True)])
    assert [r.counted for r in out.rows] == [False, True] and out.after.numerator == 7
