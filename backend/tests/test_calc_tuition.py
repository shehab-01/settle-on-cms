"""WO-04 등록금 부담률 — 산출 대상 판정, 천원 절사·산식, 기준 판정·상태.

The WO §9 acceptance cases (TC-01~03) are in test_tc_wo.py; see docs/ieqas-test-cases.md.
"""

from datetime import date
from decimal import Decimal

import pytest

from ieqas.calc.tuition import DomesticIn, TuitionRecordIn, classify_records, compute_tuition
from tests.builders import ctx, roster, student

D25, D26 = date(2025, 9, 1), date(2026, 3, 2)
DOMESTIC = [DomesticIn("2025-2", 2, 20_000_000, 0), DomesticIn("2026-1", 2, 20_000_000, 0)]


def rec(row: int, no: str, semester: str = "2025-2", billed: int | None = 4_000_000, paid: date | None = D25,
        **kwargs) -> TuitionRecordIn:
    kwargs.setdefault("refunded", False)  # complete rows: 환불여부 and the scholarship checks entered (WO-18)
    if kwargs.get("scholarship_amount"):
        kwargs.setdefault("scholarship_confirmed", True)
        kwargs.setdefault("scholarship_settled", True)
    return TuitionRecordIn(row_no=row, student_no=no, semester=semester, billed_amount=billed, paid_date=paid, **kwargs)


def by_row(rows):
    return {r.row_no: r for r in rows}


# ───────────── 산출 대상 판정 ─────────────


def test_tuition_population_by_school_type() -> None:
    students = roster(student("u1"), student("g1", program_level="석사"), student("p1", program_level="전문기술석사"),
                      student("a1", program_level="전문학사"))
    records = [rec(1, "u1"), rec(2, "g1"), rec(3, "p1"), rec(4, "a1")]
    univ = by_row(classify_records(records, students, ctx("monitoring", "univ4")))
    assert [univ[i].included_before for i in (1, 2, 3, 4)] == [True, False, False, False]
    assert univ[2].reasons == ["산출 대상 과정 아님 (석사)"]
    grad_univ = by_row(classify_records(records, students, ctx("monitoring", "grad_univ")))
    assert [grad_univ[i].included_before for i in (1, 2, 3, 4)] == [False, True, False, False]
    college = by_row(classify_records(records, students, ctx("monitoring", "college")))
    assert [college[i].included_before for i in (1, 2, 3, 4)] == [False, False, False, True]


def test_tuition_payment_and_date_rules_option1() -> None:
    s = roster(*(student(f"s{i}") for i in range(1, 9)))
    records = [
        rec(1, "s1", paid=date(2025, 10, 1)),  # on the basis date → in
        rec(2, "s2", paid=date(2025, 10, 2)),  # after → out
        rec(3, "s3", payment_method="분할", paid=date(2025, 9, 30)),  # split, completed in time → in
        rec(4, "s4", payment_method="분할", paid=date(2025, 11, 30)),  # split, not completed → out
        rec(5, "s5", payment_method="일부"),
        rec(6, "s6", refunded_or_leave=True),
        rec(7, "s7", paid=None),
        rec(8, "s8", "2026-1", paid=date(2026, 4, 20)),  # 26-1 basis is 4.1 under option 1
    ]
    rows = by_row(classify_records(records, s, ctx("monitoring", "univ4", tuition_basis_option="option1")))
    assert {i for i, r in rows.items() if r.included_before} == {1, 3}
    assert rows[2].reasons == ["기준일 이후 납부"]
    assert rows[4].reasons == ["분할납부 미완료"]
    assert rows[5].reasons == ["일부 납부"]
    assert rows[6].reasons == ["휴학·자퇴·환불"]
    assert rows[7].reasons == ["납부일자 누락"]
    assert rows[8].reasons == ["기준일 이후 납부"]


def test_tuition_option2_moves_the_cutoff() -> None:
    s = roster(student("s1"), student("s2"))
    records = [rec(1, "s1", "2026-1", paid=date(2026, 4, 20)), rec(2, "s2", "2025-2", paid=date(2025, 12, 31))]
    rows = classify_records(records, s, ctx("monitoring", "univ4", tuition_basis_option="option2"))
    assert all(r.included_before for r in rows)


def test_tuition_two_semesters_count_twice_and_duplicates_once() -> None:
    s = roster(student("s1"))
    rows = classify_records([rec(1, "s1", "2025-2"), rec(2, "s1", "2026-1", paid=D26), rec(3, "s1", "2026-1", paid=D26)],
                            s, ctx())
    assert [r.included_before for r in rows] == [True, True, False]
    assert rows[2].reasons == ["중복 행 (같은 학생·학기)"]


def test_tuition_scholarship_types() -> None:
    s = roster(*(student(f"s{i}") for i in range(1, 6)))
    records = [
        rec(1, "s1", scholarship_amount=1_000_000, scholarship_type="성적우수", scholarship_paid_date=D25),
        rec(2, "s2", scholarship_amount=1_000_000, scholarship_type="교외", scholarship_paid_date=D25),
        rec(3, "s3", scholarship_amount=1_000_000, scholarship_type="생활비성", scholarship_paid_date=D25),
        rec(4, "s4", scholarship_amount=5_000_000, scholarship_type="외국인전형", scholarship_paid_date=date(2025, 11, 1)),
        rec(5, "s5", scholarship_amount=5_000_000, scholarship_type="외국인전형", scholarship_paid_date=date(2025, 11, 1),
            note="회계 마감 지연"),
    ]
    rows = by_row(classify_records(records, s, ctx()))
    assert all(r.included_before for r in rows.values())  # scholarship problems never drop the row
    assert [rows[i].counted_scholarship for i in range(1, 6)] == [1_000_000, 0, 0, 5_000_000, 5_000_000]
    assert rows[2].warnings == ["교외 장학금 제외"]
    assert rows[3].warnings == ["생활비성 지원 제외"]
    # scholarship > tuition: kept as is, with the T-18 warning
    assert rows[4].warnings == ["장학금이 고지액보다 많음: 보정하지 않고 입력값대로 반영", "기준일 이후 장학금 입금: 비고에 지연사유 필요"]
    assert rows[5].warnings == ["장학금이 고지액보다 많음: 보정하지 않고 입력값대로 반영"]  # 지연사유 given


def test_tuition_unknown_student_and_claims() -> None:
    s = roster(student("s1"), student("s2"), student("g1", program_level="박사"))
    records = [
        rec(1, "nobody"),
        rec(2, "s1", is_claim=True),  # eligible 소명자: after only
        rec(3, "s2", paid=date(2025, 12, 1), is_claim=True),  # 소명 waives the late payment
        rec(4, "g1", is_claim=True),  # population is not waived
    ]
    rows = by_row(classify_records(records, s, ctx()))
    assert rows[1].reasons == ["학생 기본정보 없음"] and not rows[1].included_after
    assert (rows[2].included_before, rows[2].included_after) == (False, True)
    assert (rows[3].included_before, rows[3].included_after) == (False, True)
    assert (rows[4].included_before, rows[4].included_after) == (False, False)


# ───────────── 천원 절사 후 산식 ─────────────


def test_tuition_totals_are_summed_in_won_then_truncated() -> None:
    s = roster(student("s1"), student("s2"))
    records = [rec(1, "s1", billed=10_000_600), rec(2, "s2", billed=10_000_600)]
    out = compute_tuition(records, s, DOMESTIC, ctx())
    assert out.before.cells["c"] == 20_001  # 20,001,200 won → 20,001 천원 (per-row truncation would give 20,000)


def test_tuition_tie_rounds_half_up() -> None:
    # ((20,000 − 3,067) / 2) / ((40,000 − 0) / 4) × 100 = 84.665 → 84.67
    s = roster(student("s1"), student("s2"))
    records = [
        rec(1, "s1", billed=10_000_500, scholarship_amount=3_000_000, scholarship_type="성적우수",
            scholarship_paid_date=D25),
        rec(2, "s2", billed=10_000_499, scholarship_amount=67_999, scholarship_type="근로", scholarship_paid_date=D25),
    ]
    out = compute_tuition(records, s, DOMESTIC, ctx())
    assert out.before.cells == {"b": 2, "c": 20_000, "d": 3_067, "e": 4, "f": 40_000, "g": 0}
    assert out.before.ratio == Decimal("84.67")


def test_tuition_after_adds_claims() -> None:
    s = roster(student("s1"), student("s2"))
    records = [rec(1, "s1", billed=4_000_000), rec(2, "s2", billed=6_000_000, is_claim=True)]
    out = compute_tuition(records, s, [DomesticIn("2025-2", 1, 5_000_000, 0), DomesticIn("2026-1", 1, 5_000_000, 0)],
                          ctx())
    assert (out.before.cells["b"], out.before.cells["c"]) == (1, 4_000)
    assert (out.after.cells["b"], out.after.cells["c"]) == (2, 10_000)
    assert out.before.ratio == Decimal("80.00")
    assert out.after.ratio == Decimal("100.00")


# ───────────── 기준 판정과 상태 ─────────────


LEVEL = {"univ4": "학부", "college": "전문학사", "grad_univ": "석사"}


def _ratio_case(foreign_net_per_capita_won: int, school_type: str):
    s = roster(student("s1", program_level=LEVEL[school_type]))
    records = [rec(1, "s1", billed=foreign_net_per_capita_won)]
    return records, s, [DomesticIn("2025-2", 1, 10_000_000, 0), DomesticIn("2026-1", 1, 10_000_000, 0)]


@pytest.mark.parametrize(
    ("track", "school_type", "capital", "foreign", "judgment", "threshold"),
    [
        ("monitoring", "univ4", True, 8_000_000, "met", "80% 이상"),
        ("monitoring", "univ4", True, 7_999_000, "not_met", "80% 이상"),
        ("monitoring", "univ4", False, 7_000_000, "met", "70% 이상"),
        ("new", "grad_univ", True, 7_999_999, "not_met", "80% 이상"),  # 79.99 after truncation
        ("new", "college", True, 7_000_000, "met", "70% 이상"),
        ("survey", "univ4", True, 5_999_000, "poor", "60% 미만 부실"),
        ("survey", "univ4", True, 6_000_000, "not_poor", "60% 미만 부실"),
        ("survey", "college", False, 5_000_000, "not_poor", "50% 미만 부실"),
    ],
)
def test_tuition_threshold_by_track(track, school_type, capital, foreign, judgment, threshold) -> None:
    records, s, dom = _ratio_case(foreign, school_type)
    out = compute_tuition(records, s, dom, ctx(track, school_type, is_capital=capital))
    assert out.after.judgment == judgment
    assert out.after.threshold == threshold


def test_tuition_no_eligible_records_is_not_computable() -> None:
    s = roster(student("s1"))
    for track, expected in (("monitoring", "not_met"), ("survey", "poor")):
        out = compute_tuition([rec(1, "s1", paid=None)], s, DOMESTIC, ctx(track))
        assert out.before.status == "not_computable"
        assert out.before.ratio is None
        assert out.before.judgment == expected


def test_tuition_missing_domestic_input() -> None:
    out = compute_tuition([rec(1, "s1")], roster(student("s1")), [], ctx())
    assert out.before.status == "missing_input"
    assert out.before.judgment is None  # the verdict waits for the input instead of failing
    assert out.before.warnings == ["내국인 집계(양식 10) 입력 필요"]
    none = compute_tuition([], roster(student("s1")), [], ctx())
    assert none.after.warnings == ["등록금·장학금 내역(양식 6) 업로드 필요", "내국인 집계(양식 10) 입력 필요"]


def test_tuition_new_univ4_with_graduate_students_only_is_excluded() -> None:
    s = roster(student("g1", program_level="석사"), student("g2", program_level="박사"))
    out = compute_tuition([rec(1, "g1")], s, DOMESTIC, ctx("new", "univ4"))
    assert out.before.status == out.after.status == "excluded"
    assert out.after.judgment is None
    # Monitoring has no exclusion rule: not computable instead (default 12).
    out = compute_tuition([rec(1, "g1")], s, DOMESTIC, ctx("monitoring", "univ4"))
    assert out.after.status == "not_computable"
