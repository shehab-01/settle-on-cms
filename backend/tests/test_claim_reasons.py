"""소명 사유 (WO-V2, V3) and the 명단 order (WO-V4) in the pure calculation, and the 비고 text of an upload."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from api.services.ieqas_upload import note_claim
from ieqas.calc.dropout import DropoutClaimIn, claim_rows
from ieqas.calc.language import LangClaimIn, compute_lang_enrolled, compute_lang_new
from ieqas.calc.law_edu import DIRECT_NAME, LawAttendanceIn, LawProgramIn, compute_law_edu
from ieqas.calc.tuition import TuitionRecordIn, classify_records, roster_order
from tests.builders import ctx, roster, student

SCHOOL = [
    LawProgramIn("P1", "법령교육", date(2025, 9, 10), 60, True),
    LawProgramIn("OLD", "입학 전 교육", date(2024, 9, 10), 30, True),  # out of the window and too short
    LawProgramIn("NOTOPIC", "생활 안내", date(2024, 9, 10), 60, False),
]


def students(*nos: str):
    return roster(*(student(no) for no in nos))


def claim(no: str, reason: int | None, *, program: str = "", evidence: bool = True, completed: bool = True, row: int = 9):
    return LawAttendanceIn(row, no, program, completed, True, evidence, reason, None, has_row=bool(program))


def status(out, no: str) -> str:
    return out.after.detail["claim_status"][no]["status"]


@pytest.mark.parametrize("reason", [1, 2, 3])
def test_the_three_reasons_count_without_a_form_7_row(reason) -> None:
    s = students("A", "B", "C", "D")
    done = LawAttendanceIn(1, "A", "P1", True)
    plain = compute_law_edu(s, SCHOOL, [done], ctx())
    out = compute_law_edu(s, SCHOOL, [done, claim("B", reason)], ctx())
    assert out.before.ratio == plain.before.ratio == Decimal("25.00")  # 소명 전 does not move
    assert out.after.ratio == Decimal("50.00") and status(out, "B") == "counted"
    # program lines + the 소명 line add up to ②
    assert out.after.detail["programs"] == [{"program_id": "P1", "name": "법령교육", "count": 1},
                                            {"program_id": "", "name": DIRECT_NAME, "count": 1}]
    assert out.after.detail["direct_claims"] == 1 and out.before.detail["direct_claims"] == 0


@pytest.mark.parametrize("reason", [1, 2, 3])
def test_the_three_reasons_count_without_evidence_and_are_marked(reason) -> None:
    """WO-R1: as 언어·중도탈락 do, unless the school setting skips a 소명 without 증빙."""
    rows = [LawAttendanceIn(1, "A", "P1", True), claim("B", reason, evidence=False)]
    out = compute_law_edu(students("A", "B"), SCHOOL, rows, ctx())
    assert (out.before.ratio, out.after.ratio) == (Decimal("50.00"), Decimal("100.00"))
    assert status(out, "B") == "counted" and out.after.detail["direct_claims"] == 1
    assert out.after.detail["claims"] == {"total": 1, "counted": 1, "no_evidence": 1, "pending": 1}
    assert [r.needs_evidence for r in out.attendance] == [False, True]

    c = ctx()
    rules = [replace(r, value_text="skip") if r.indicator == "CLAIM_WITHOUT_EVIDENCE" else r for r in c.rules.rules]
    strict = compute_law_edu(students("A", "B"), SCHOOL, rows,
                             replace(c, rules=replace(c.rules, rules=rules, _cache={})))
    assert strict.after.ratio == Decimal("50.00") and status(strict, "B") == "no_evidence"
    assert strict.after.detail["claims"] == {"total": 1, "counted": 0, "no_evidence": 1, "pending": 1}
    row = next(r for r in strict.attendance if r.student_no == "B")
    assert not row.counted_after and row.needs_evidence and row.reasons[0].startswith("증빙 필요")


def test_before_admission_skips_minutes_and_window_but_not_completion_or_topic() -> None:
    s = students("A", "B", "C", "D")
    out = compute_law_edu(s, SCHOOL, [claim("A", 1, program="OLD"), claim("B", 1, program="OLD", completed=False),
                                      claim("C", 1, program="NOTOPIC"), claim("D", 4, program="OLD")], ctx())
    assert out.before.numerator == 0 and out.after.numerator == 1
    assert {no: status(out, no) for no in "ABCD"} == {"A": "counted", "B": "not_counted", "C": "not_counted",
                                                      "D": "not_counted"}  # 기타 skips no check


def test_other_programs_count_whatever_the_row_says_and_once_per_student() -> None:
    s = students("A", "B")
    out = compute_law_edu(s, SCHOOL, [
        LawAttendanceIn(1, "A", "P1", True), claim("A", 2),               # already met
        claim("B", 3, program="P1", completed=False), claim("B", 2),      # one student, two 소명
        claim("X", 2)], ctx())                                            # not enrolled
    assert out.after.numerator == 2 and out.after.detail["direct_claims"] == 1
    assert status(out, "A") == "already_met" and status(out, "X") == "outside"
    assert sum(r.counted_after for r in out.attendance) == 2


def test_other_and_blank_reasons_need_a_form_7_row() -> None:
    out = compute_law_edu(students("A", "B"), SCHOOL, [claim("A", 4), claim("B", None)], ctx())
    assert out.after.numerator == 0 and status(out, "A") == status(out, "B") == "not_counted"


def test_a_claim_without_a_reason_still_counts() -> None:
    out = compute_law_edu(students("A"), SCHOOL, [claim("A", None, program="P1", evidence=False)], ctx())
    assert out.after.numerator == 1 and status(out, "A") == "counted"


# ───────────── 명단 order (WO-V4) ─────────────


def test_tuition_order_is_term_then_claims_then_row() -> None:
    def rec(row, no, sem, is_claim=False):
        return TuitionRecordIn(row, no, sem, 4_000_000, date(2025, 8, 20), is_claim=is_claim, refunded=False)

    c = ctx()
    rows = classify_records([rec(1, "A", "2026-1"), rec(2, "A", "2025-2"), rec(3, "B", "2025-2", True),
                             rec(4, "B", "2026-1", True), rec(5, "C", "2025-2")], students("A", "B", "C"), c)
    assert [r.row_no for r in roster_order(rows, c)] == [3, 2, 5, 4, 1]


def test_law_order_is_term_then_claims_then_row() -> None:
    s = students("A", "B", "C", "D")
    out = compute_law_edu(s, SCHOOL, [
        LawAttendanceIn(1, "A", "P1", True), claim("B", None, program="P1", row=2),
        LawAttendanceIn(3, "C", "OLD", True), claim("D", 2)], ctx())
    assert [r.student_no for r in out.attendance] == ["C", "B", "A", "D"]  # 24-2 → 25-2, a 소명 without a row last


def test_language_and_dropout_order() -> None:
    s = roster(student("N1", admission_term="2026-1", admission_date=date(2026, 3, 1)),
               student("N2", admission_term="2026-1", admission_date=date(2026, 3, 1)),
               student("N3", admission_term="2025-2", admission_date=date(2025, 9, 1)))
    new = compute_lang_new(s, [], [LangClaimIn("N2", 6)], ctx())
    assert [r.student_no for r in new.rows] == ["N3", "N2", "N1"]
    enrolled = compute_lang_enrolled(s, [], [LangClaimIn("N2", 5)], ctx())
    assert [r.student_no for r in enrolled.rows] == ["N2", "N1", "N3"]
    rows = claim_rows([DropoutClaimIn("A", 1, "2025-2"), DropoutClaimIn("B", 1, "2025-1"), DropoutClaimIn("C", 1)],
                      {}, frozenset(), ctx("monitoring"))
    assert [r.student_no for r in rows] == ["B", "A", "C"]


# ───────────── 비고 of an upload ─────────────


@pytest.mark.parametrize(("note", "expected"), [
    (None, (False, None, None)),
    ("분할 납부", (False, None, None)),
    ("소명자", (True, None, None)),
    ("소명자: 기준일 이후 납부 (10.14 완납)", (True, 1, "10.14 완납")),
    ("소명자: 분할납부 완납", (True, 2, None)),
    ("소명 : 기타: 계좌 오류", (True, 4, "계좌 오류")),
    ("학교 사정으로 지연 소명", (True, None, "학교 사정으로 지연 소명")),
])
def test_note_claim(note, expected) -> None:
    c = note_claim("tuition", note)
    assert (c["is_claim"], c["claim_reason"], c["claim_memo"]) == expected


def test_memo_explains_a_late_scholarship() -> None:
    rec = TuitionRecordIn(1, "A", "2025-2", 4_000_000, date(2025, 12, 1), is_claim=True, refunded=False,
                          scholarship_amount=100, scholarship_type="교내", scholarship_paid_date=date(2025, 12, 1),
                          scholarship_confirmed=True, scholarship_settled=True)
    late = "기준일 이후 장학금 입금: 비고에 지연사유 필요"
    assert late in classify_records([rec], students("A"), ctx())[0].warnings
    assert late not in classify_records([replace(rec, claim_memo="지급 지연")], students("A"), ctx())[0].warnings
