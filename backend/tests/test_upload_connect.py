"""열 연결 (WO-H9) and the wrong form (WO-H10) on plain tables, without a database."""

from __future__ import annotations

from datetime import date

from ieqas.uploads.connect import better_form, review, to_check
from ieqas.uploads.forms import FORMS, VISA_SPEC, template_header
from ieqas.uploads.reader import locate_in, map_headers, missing_required

LANGUAGE = ["학번", "성명", "자격증명", "급수", "취득점수", "취득일"]
ROWS = [["S1", "가", "TOPIK", "3급", 130, date(2025, 5, 1)], ["S2", "나", "IELTS", None, 5.5, date(2025, 6, 1)]]
FEES = ["학번", "성명", "학기", "등록금 고지액", "납부일자", "납부방식", "환불여부", "장학금 수혜액"]


def test_the_language_file_of_the_trial_connects_by_its_synonyms() -> None:
    mapping, _ = map_headers(LANGUAGE, FORMS["2"])
    assert (mapping["test"], mapping["grade"], mapping["score"]) == (2, 3, 4)
    links = review(FORMS["2"], LANGUAGE, ROWS, mapping)
    assert {links[k].state for k in ("student_no", "test", "grade", "score")} == {"ok"}


def test_a_grade_connected_as_the_test_is_doubted_and_the_right_columns_are_recommended() -> None:
    links = review(FORMS["2"], LANGUAGE, ROWS, {"student_no": 0, "name": 1, "test": 3, "score": 4})
    assert links["test"].state == "doubt" and links["test"].suggest == 2
    assert links["test"].message.startswith("연결이 맞는지 확인하세요") and "3급" in links["test"].message
    assert links["grade"].suggest == 3 and to_check(links) >= 1


def test_a_partial_name_is_only_recommended() -> None:
    headers = ["학번", "등록금 고지액(원, 감면 전)", "학기구분"]
    mapping, _ = map_headers(headers, FORMS["6"])
    assert mapping == {"student_no": 0}
    links = review(FORMS["6"], headers, [["S1", 4_000_000, "2025-2"]], mapping)
    assert (links["billed_amount"].state, links["billed_amount"].suggest) == ("missing", 1)
    assert (links["semester"].state, links["semester"].suggest) == ("missing", 2)


def test_one_column_for_two_items_is_said_at_both() -> None:
    links = review(FORMS["2"], LANGUAGE, ROWS, {"student_no": 0, "test": 2, "grade": 3, "score": 3})
    assert links["grade"].state == links["score"].state == "shared"
    assert "점수" in links["grade"].message and "등급" in links["score"].message


def test_the_form_a_file_looks_like() -> None:
    specs = (*FORMS.values(), VISA_SPEC)
    fees = [("Sheet1", [FEES, ["S1", "가", "2025-2", 1, None, None, "N", 0]])]
    best, now = better_form(fees, FORMS["5"], specs)
    assert best.code == "6" and best.matched == len(FEES) and now.matched == 2
    assert better_form(fees, FORMS["6"], specs) is None
    for code, spec in FORMS.items():  # a blank form is never taken for another
        table = [("Sheet1", [[template_header(c) for c in spec.columns if c.in_template]])]
        assert better_form(table, spec, specs) is None, code
        assert len(locate_in(table, spec).mapping) == len(table[0][1][0]), code


def test_the_blank_form_says_when_the_status_date_is_required() -> None:
    column = FORMS["1"].column("status_changed_on")
    assert template_header(column) == "학적변동일 (학적상태가 재학이 아니면 학적변동일 필수)"


def test_a_column_of_no_is_a_good_yes_no_column() -> None:
    headers = ["학번", "학기", "등록금 고지액", "환불여부"]
    links = review(FORMS["6"], headers, [["S1", "2025-2", 1, "N"], ["S2", "2025-2", 1, "N"]], map_headers(headers, FORMS["6"])[0])
    assert links["refunded"].state == "ok" and to_check(links) == 0


def test_the_student_list_of_the_honam_file_connects_by_name() -> None:
    """The CEO's test file of 2026-12-28: only 입학유형 is left to choose by hand."""
    headers = ["학과(부)", "학번", "성명", "입학구분", "학적구분", "변동일", "이중언어트랙", "과정구분", "입학학기"]
    mapping, _ = map_headers(headers, FORMS["1"])
    assert (mapping["department"], mapping["enrollment_status"], mapping["status_changed_on"]) == (0, 4, 5)
    assert missing_required(FORMS["1"], mapping) == ["입학유형"]
