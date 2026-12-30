"""WO-19 등록금 산출 규칙 — TC-17 (환불 제외), TC-18 (복학자), T-14 학적, T-16 장학금 확정, T-17 정렬, T-18 경고, U-18."""

from datetime import date

from ieqas.calc.tuition import DomesticIn, TuitionRecordIn, classify_records, compute_tuition
from tests.builders import ctx, roster, student

PAID = date(2025, 8, 26)  # a normal 2025-2 payment
DOMESTIC = [DomesticIn("2025-2", 2, 20_000_000, 0), DomesticIn("2026-1", 2, 20_000_000, 0)]


def rec(row: int, no: str, semester: str = "2025-2", paid: date | None = PAID, **kwargs) -> TuitionRecordIn:
    kwargs.setdefault("refunded", False)  # complete rows: 환불여부 and the scholarship checks entered (WO-18)
    if kwargs.get("scholarship_amount"):
        kwargs.setdefault("scholarship_confirmed", True)
        kwargs.setdefault("scholarship_settled", True)
    return TuitionRecordIn(row_no=row, student_no=no, semester=semester, billed_amount=4_000_000, paid_date=paid,
                           **kwargs)


def classify(records, *students):
    return {r.row_no: r for r in classify_records(records, roster(*students), ctx())}


def test_tc17_partial_refund_is_excluded_with_its_reason() -> None:
    rows = classify([rec(1, "a", refunded=True), rec(2, "b", refunded=False), rec(3, "c")],
                    student("a"), student("b"), student("c"))
    assert not rows[1].included_before and rows[1].reasons == ["환불"]
    assert rows[2].included_before and rows[3].included_before  # N and blank both count


def test_tc17_refund_is_waived_by_a_claim_like_the_other_payment_rules() -> None:
    rows = classify([rec(1, "a", refunded=True, is_claim=True)], student("a"))
    assert not rows[1].included_before and rows[1].included_after


def test_tc18_returning_student_paid_before_the_semester_is_excluded() -> None:
    back = student("a", enrollment_status="재학", status_changed_on=date(2025, 9, 1))  # 복학 2025-09-01
    on_time = student("b", enrollment_status="재학", status_changed_on=date(2025, 9, 1))
    rows = classify([rec(1, "a", paid=date(2025, 2, 20), returned_on=date(2025, 9, 1)),  # paid for 2025-1
                     rec(2, "b", paid=date(2025, 8, 20), returned_on=date(2025, 9, 1))],  # paid for 2025-2
                    back, on_time)
    assert not rows[1].included_before and rows[1].reasons == ["기준학기 이전 납부 후 복학"]
    assert rows[2].included_before and rows[2].reasons == []


def test_tc18_window_is_per_semester() -> None:
    rows = classify([rec(1, "a", semester="2026-1", paid=date(2025, 8, 20), returned_on=date(2026, 3, 2)),
                     rec(2, "b", semester="2026-1", paid=date(2026, 2, 10), returned_on=date(2026, 3, 2))],
                    student("a"), student("b"))
    assert rows[1].reasons == ["기준학기 이전 납부 후 복학"] and rows[2].included_before


def test_tc18_no_return_date_means_no_return_rule() -> None:
    rows = classify([rec(1, "a", paid=date(2025, 2, 20))], student("a"))
    assert rows[1].included_before  # an early payment alone is not a reason


def test_t14_leave_or_withdrawal_by_the_record_excludes_the_semester() -> None:
    rows = classify(
        [rec(1, "leave", semester="2026-1", paid=date(2026, 2, 20)),
         rec(2, "quit", paid=date(2025, 8, 20)),
         rec(3, "quit_later", paid=date(2025, 8, 20)),
         rec(4, "grad", paid=date(2025, 8, 20))],
        student("leave", enrollment_status="휴학", status_changed_on=date(2026, 4, 15)),  # leave during 2026-1
        student("quit", enrollment_status="자퇴", status_changed_on=date(2025, 11, 3)),  # quit during 2025-2
        student("quit_later", enrollment_status="자퇴", status_changed_on=date(2026, 3, 10)),  # after 2025-2 ended
        student("grad", enrollment_status="졸업", status_changed_on=date(2026, 2, 20)),  # graduated at the end
    )
    assert rows[1].reasons == ["휴학 (학적: 해당 학기 미이수)"]
    assert rows[2].reasons == ["자퇴 (학적: 해당 학기 미이수)"]
    assert rows[3].included_before and rows[4].included_before


def test_t16_unconfirmed_or_unsettled_scholarships_do_not_count() -> None:
    kw = dict(scholarship_amount=1_000_000, scholarship_type="성적우수", scholarship_paid_date=date(2025, 9, 10))
    rows = classify([rec(1, "a", scholarship_confirmed=False, **kw), rec(2, "b", scholarship_settled=False, **kw),
                     rec(3, "c", scholarship_confirmed=True, scholarship_settled=True, **kw), rec(4, "d", **kw)],
                    student("a"), student("b"), student("c"), student("d"))
    assert [rows[i].counted_scholarship for i in (1, 2, 3, 4)] == [0, 0, 1_000_000, 1_000_000]
    assert rows[1].warnings == ["지급 미확정 장학금 제외"] and rows[2].warnings == ["결산서 미반영 장학금 제외"]
    assert all(rows[i].included_before for i in (1, 2, 3, 4))  # the row stays, only the scholarship goes


def test_t18_scholarship_above_tuition_is_kept_and_warned() -> None:
    rows = classify([rec(1, "a", scholarship_amount=4_500_000, scholarship_type="외국인전형",
                         scholarship_paid_date=date(2025, 9, 10))], student("a"))
    assert rows[1].counted_scholarship == 4_500_000
    assert rows[1].warnings == ["장학금이 고지액보다 많음: 보정하지 않고 입력값대로 반영"]


def test_t17_roster_is_listed_by_semester_then_row() -> None:
    records = [rec(1, "a", semester="2026-1", paid=date(2026, 2, 20)), rec(2, "b"), rec(3, "a"),
               rec(4, "b", semester="2026-1", paid=date(2026, 2, 20))]
    outcome = compute_tuition(records, roster(student("a"), student("b")), DOMESTIC, ctx())
    assert [(r.semester, r.row_no) for r in outcome.rows] == [("2025-2", 2), ("2025-2", 3), ("2026-1", 1),
                                                              ("2026-1", 4)]
    assert outcome.before.cells["b"] == 4  # two semesters for the same student count twice


def test_u18_paid_amount_without_billed_amount_says_what_is_missing() -> None:
    record = TuitionRecordIn(row_no=1, student_no="a", semester="2025-2", billed_amount=None, paid_date=PAID,
                             paid_amount=3_500_000)
    rows = classify([record], student("a"))
    assert not rows[1].included_after and rows[1].reasons == ["고지액 누락 (납부액만 있음: 고지액 필요)"]


def test_a_payment_left_out_by_a_later_return_is_warned_about() -> None:
    back = student("a", enrollment_status="재학", status_changed_on=date(2026, 3, 2))
    out = compute_tuition([rec(1, "a"), rec(2, "b")], roster(back, student("b")), DOMESTIC, ctx())
    assert [r.included_before for r in out.rows] == [False, True]
    found = [w for w in out.after.warnings if "복학일" in w]
    assert len(found) == 1 and "재학생 1명" in found[0] and found[0].endswith("학번 a")
    out = compute_tuition([rec(2, "b")], roster(back, student("b")), DOMESTIC, ctx())
    assert not [w for w in out.after.warnings if "복학일" in w]  # no payment of that semester was left out
