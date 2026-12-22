"""WO-18 / X-03 — 미입력 → 확정 불가 (TC-20), and where a blank item does not hold an indicator back."""

from datetime import date
from decimal import Decimal

from ieqas.calc import missing
from ieqas.calc.law_edu import LawAttendanceIn, LawProgramIn
from ieqas.calc.tuition import DomesticIn, TuitionRecordIn, classify_records, compute_tuition
from ieqas.domain import Indicator, Judgment, ResultStatus
from ieqas.pipeline import TenantData, calculate
from tests import ieqas_sample as sample
from tests.builders import ctx, roster, student

PAID = date(2025, 8, 20)
DOMESTIC = [DomesticIn("2025-2", 2, 20_000_000, 0), DomesticIn("2026-1", 2, 20_000_000, 0)]


def rec(row: int, no: str, **kwargs) -> TuitionRecordIn:
    defaults = dict(semester="2025-2", billed_amount=8_000_000, paid_date=PAID, refunded=False)
    return TuitionRecordIn(row_no=row, student_no=no, **(defaults | kwargs))


def fields(value) -> list[tuple[str, str]]:
    return [(f["source"], f["field"]) for f in value.detail["missing"]["fields"]]


# ───────────── TC-20 ─────────────


def test_tc20_blank_required_item_makes_tuition_indeterminate() -> None:
    s = roster(student("a"))
    out = compute_tuition([rec(1, "a", refunded=None)], s, DOMESTIC, ctx())
    for value in (out.before, out.after):
        assert (value.status, value.judgment, value.margin) == (ResultStatus.MISSING_INPUT, None, None)
        assert value.ratio == Decimal("80.00") and value.detail["provisional"]  # 잠정 value kept
        assert fields(value) == [("6", "refunded")]
        assert value.detail["missing"]["items"][0] == {
            "source": "6", "field": "refunded", "student_no": "a", "semester": "2025-2", "program_id": None,
            "row_no": 1, "label": "환불여부"}
        assert value.warnings[-1].startswith("확정 불가: 미입력 1건 (환불여부 1건)")

    filled = compute_tuition([rec(1, "a", refunded=False)], s, DOMESTIC, ctx())  # 보완 입력 → judged
    assert (filled.before.status, filled.before.judgment) == (ResultStatus.OK, Judgment.MET)


def test_tc20_verdict_waits_only_when_the_item_could_change_it() -> None:
    data = sample.sample_data()
    data.tuition = [r.__class__(**{**r.__dict__, "refunded": None}) for r in data.tuition]
    calc = calculate(data, sample.sample_ctx())
    tuition = next(i for i in calc.verdict.items if i.key == Indicator.TUITION)
    assert tuition.state == "missing"
    assert calc.verdict.verdict == "pass"  # 3 of the 4 core indicators already met: 확정 불가 cannot change it

    data.dropout = None  # now 2 good + 2 open: the verdict cannot be settled
    calc = calculate(data, sample.sample_ctx())
    assert calc.verdict.verdict == "incomplete" and calc.verdict.label.startswith("확정 불가")


# ───────────── 등록금 items ─────────────


def test_scholarship_items_are_required_only_for_counted_types() -> None:
    s = roster(student("a"), student("b"), student("c"), student("d"))
    rows = classify_records([
        rec(1, "a", scholarship_amount=100, scholarship_type=None),
        rec(2, "b", scholarship_amount=100, scholarship_type="성적우수"),
        rec(3, "c", scholarship_amount=100, scholarship_type="교외"),  # not counted anyway
        rec(4, "d", scholarship_amount=100, scholarship_type="성적우수", scholarship_confirmed=True,
            scholarship_settled=False),
    ], s, ctx())
    assert [r.missing for r in rows] == [["scholarship_type"], ["scholarship_confirmed", "scholarship_settled"], [],
                                        []]


def test_rows_out_for_another_reason_do_not_hold_the_indicator() -> None:
    s = roster(student("a"), student("b", enrollment_status="휴학", status_changed_on=date(2025, 9, 15)),
               student("c", program_level="석사"))
    out = compute_tuition([
        rec(1, "a", refunded=True, scholarship_amount=100, scholarship_type="성적우수"),  # 환불: out
        rec(2, "b", refunded=None),  # 휴학 in the semester: out
        rec(3, "c", refunded=None),  # not in the 학부 population
        rec(4, "a", semester="2026-1", paid_date=date(2026, 3, 2)),
    ], s, DOMESTIC, ctx())
    assert [r.missing for r in out.rows] == [[], [], [], []]
    assert out.before.status == ResultStatus.OK


def test_claim_rows_still_need_their_items() -> None:
    """A 소명 row counts in 소명 후 although a payment rule excludes it in 소명 전, so its blanks matter."""
    s = roster(student("a"))
    rows = classify_records([rec(1, "a", paid_date=date(2025, 12, 1), refunded=None, is_claim=True)], s, ctx())
    assert rows[0].missing == ["refunded"]


def test_blank_billed_and_level_are_missing_not_just_excluded() -> None:
    s = roster(student("a", program_level=None), student("b"))
    out = compute_tuition([rec(1, "a"), rec(2, "b", billed_amount=None, paid_amount=3_500_000)], s, DOMESTIC, ctx())
    assert [r.missing for r in out.rows] == [["program_level"], ["billed_amount"]]
    assert out.rows[1].reasons == ["고지액 누락 (납부액만 있음: 고지액 필요)"]
    assert fields(out.before) == [("1", "program_level"), ("6", "billed_amount")]


def test_status_without_change_date_is_missing() -> None:
    s = roster(student("a", enrollment_status="자퇴", status_changed_on=None))
    rows = classify_records([rec(1, "a")], s, ctx())
    assert rows[0].missing == ["status_changed_on"] and rows[0].included_before  # 잠정: counted


def test_domestic_semester_missing() -> None:
    s = roster(student("a"))
    out = compute_tuition([rec(1, "a")], s, DOMESTIC[:1], ctx())
    assert fields(out.before) == [("10", "semester")]
    assert out.before.detail["missing"]["items"][0]["semester"] == "2026-1"


def test_returned_on_comes_from_form_1() -> None:
    """T-15: a student now 재학 with a 학적변동일 came back on that day; paying before the window excludes."""
    s = roster(student("a", status_changed_on=date(2025, 9, 1)))
    rows = classify_records([rec(1, "a", paid_date=date(2025, 5, 2))], s, ctx())
    assert "기준학기 이전 납부 후 복학" in rows[0].reasons


# ───────────── form (1) items: language and 법령교육 ─────────────


def test_language_new_needs_admission_items_only_for_possible_new_students() -> None:
    s = roster(
        student("new", admission_term="2026-1", entry_track=None),
        student("kind", admission_kind=None, admission_term="2026-1"),
        student("readmit", admission_kind="재입학", admission_term="2026-1", entry_track=None),  # not 신입
        student("old", admission_term="2023-1", entry_track=None),  # not 신입
    )
    items = missing.lang_new_missing(s, ctx())
    assert sorted((i.student_no, i.field) for i in items) == [("kind", "admission_kind"), ("new", "entry_track")]


def test_language_enrolled_and_law_need_the_status_date() -> None:
    s = roster(student("left", enrollment_status="자퇴", status_changed_on=None),
               student("gone", enrollment_status="졸업", status_changed_on=date(2024, 2, 20)))
    assert [(i.student_no, i.field) for i in missing.lang_enrolled_missing(s, ctx())] == [("left", "status_changed_on")]
    assert [(i.student_no, i.field) for i in missing.law_missing(s, ctx())] == [("left", "status_changed_on")]


def test_pipeline_marks_language_and_law() -> None:
    data = sample.sample_data()
    old = sample.student_no(sample.N - 1)  # admitted 2024: in every population
    data.students[old] = data.students[old].__class__(**{**data.students[old].__dict__, "program_level": None})
    data.law_program_gaps = {"P1": {"minutes"}, "P9": {"edu_date"}}  # P9 has no attendees
    calc = calculate(data, sample.sample_ctx())
    law = calc.outcomes[Indicator.LAW_EDU].after
    assert law.status == ResultStatus.MISSING_INPUT
    assert fields(law) == [("1", "program_level"), ("9", "minutes")]
    assert calc.outcomes[Indicator.LANG_ENROLLED].after.status == ResultStatus.MISSING_INPUT
    assert calc.outcomes[Indicator.LANG_NEW].after.status == ResultStatus.OK  # admitted 2024: known not 신입
    assert calc.outcomes[Indicator.DROPOUT].after.status == ResultStatus.OK  # judged on 공시 values


def test_excluded_indicator_stays_excluded() -> None:
    s = roster(student("g", program_level="석사", entry_track=None))
    out = compute_tuition([rec(1, "g", refunded=None)], s, DOMESTIC, ctx("new"))
    assert out.before.status == ResultStatus.EXCLUDED  # 신규, graduate students only: tuition not used (편람 p.19)


def test_empty_school_keeps_the_upload_messages() -> None:
    calc = calculate(TenantData(), ctx())
    tuition = calc.outcomes[Indicator.TUITION].before
    assert tuition.status == ResultStatus.MISSING_INPUT and "missing" not in tuition.detail
    assert any("양식 6" in w for w in tuition.warnings)


def test_law_attendance_without_program_items() -> None:
    s = roster(student("a"))
    data = TenantData(students=s, law_programs=[LawProgramIn("P1", "법령", date(2025, 5, 1), 60, True)],
                      law_attendance=[LawAttendanceIn(1, "a", "P1", True, False, False)])
    calc = calculate(data, ctx())
    assert calc.outcomes[Indicator.LAW_EDU].after.status == ResultStatus.OK
