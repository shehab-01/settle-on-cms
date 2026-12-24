"""WO-17 / X-02 가로 펼침 변환 — TC-19 (From·To 학기 → 학생·학기 행)."""

from datetime import datetime
from io import BytesIO

from openpyxl import Workbook

from ieqas.uploads.forms import FORMS
from ieqas.uploads.reader import (
    lacks_terms,
    locate,
    missing_required,
    parse_table,
    parse_upload,
    two_line_header,
)

SPEC = FORMS["6"]
# 호남대-style layout from WO §6: one row per student, From and To semesters side by side.
HEADER = ("학번,성명,From 학기,From 등록금,From 납부일자,From 장학금액,From 입금일자,"
          "To 학기,To 등록금,To 납부일자,To 장학금액,To 입금일자,장학금 구분")


def wide_csv(*rows: str) -> bytes:
    return ("\n".join((HEADER, *rows)) + "\n").encode()


def test_tc19_both_semesters_give_two_rows_one_gives_one() -> None:
    content = wide_csv(
        "A1,가,2025년도 2학기,4000000,2025-08-26,500000,2025-09-10,2026년도 1학기,4100000,2026-02-20,0,,성적우수",
        "A2,나,2025년도 2학기,3900000,2025-08-27,0,,,,,,,",
        "A3,다,,,,,,2026년도 1학기,4200000,2026-02-21,0,,",
    )
    parsed = parse_upload(content, "honam.csv", SPEC, row_limit=100)
    got = [(r.row_no, r.part, r.values["student_no"], r.values["semester"], r.values["billed_amount"])
           for r in parsed.rows]
    assert got == [(2, "From", "A1", "2025-2", 4_000_000), (2, "To", "A1", "2026-1", 4_100_000),
                   (3, "From", "A2", "2025-2", 3_900_000), (4, "To", "A3", "2026-1", 4_200_000)]
    assert not any(r.errors for r in parsed.rows)


def test_tc19_shared_columns_go_to_both_rows_and_per_semester_ones_do_not() -> None:
    parsed = parse_upload(wide_csv(
        "A1,가,2025-2,4000000,2025-08-26,500000,2025-09-10,2026-1,4100000,2026-02-20,0,,성적우수"),
        "honam.csv", SPEC, row_limit=100)
    first, second = parsed.rows
    assert first.values["scholarship_type"] == second.values["scholarship_type"] == "성적우수"
    assert (first.values["scholarship_amount"], second.values["scholarship_amount"]) == (500_000, 0)
    assert (first.label, second.label) == ("2행 (From)", "2행 (To)")


def test_tc19_a_half_filled_semester_is_checked_on_its_own() -> None:
    parsed = parse_upload(wide_csv("A1,가,2025-2,4000000,2025-08-26,0,,,4100000,2026-02-20,0,,"),
                          "honam.csv", SPEC, row_limit=100)
    first, second = parsed.rows
    assert not first.errors and second.errors == ["학기 누락"]


def test_tc19_same_student_and_semester_twice_is_a_duplicate() -> None:
    parsed = parse_upload(wide_csv("A1,가,2025-2,4000000,2025-08-26,0,,2025-2,4000000,2025-08-26,0,,"),
                          "honam.csv", SPEC, row_limit=100)
    assert parsed.rows[1].errors == ["중복 행: 2행 (From)과 같은 학번·학기"]


def test_a_mapping_turns_wide_reading_on_and_off() -> None:
    """The CMS passes its own column mapping (saved per school); without To columns the file reads narrow."""
    content = wide_csv("A1,가,2025-2,4000000,2025-08-26,0,,2026-1,4100000,2026-02-20,0,,")
    found = locate(content, "honam.csv", SPEC)
    narrow = {k: v for k, v in found.mapping.items() if not k.endswith("__to")}
    assert len(parse_table(found.table, found.header_idx, narrow, SPEC, 100).rows) == 1
    assert len(parse_table(found.table, found.header_idx, found.mapping, SPEC, 100).rows) == 2


def test_wide_columns_are_not_in_the_blank_form() -> None:
    from ieqas.uploads.templates import template_workbook

    parsed = parse_upload(template_workbook("6"), "form6.xlsx", SPEC, row_limit=100)
    assert not any(k.endswith("__to") for k in parsed.mapping)
    assert {"refunded", "returned_on", "scholarship_confirmed", "scholarship_settled"} <= set(parsed.mapping)


# ───────────── 두 줄 머리글, 학기 열 없음 (WO-M1, M2: 호남대형_등록금_샘플.xlsx) ─────────────

TERMS = {"From": "2025-2", "To": "2026-1"}


def honam_xlsx(*rows: list, no_format: str = "General") -> bytes:
    """The sample file's layout: titles merged over two lines, no cell that names a semester."""
    ws = (wb := Workbook()).active
    ws.append(["연번", "학과", "학과명", "학년", "학번", "성명", "From 학기", None, None, None, "To 학기", None, None, None])
    ws.append([None] * 6 + ["등록금", "납부일자", "장학금액", "입금일자"] * 2)
    for r in rows:
        ws.append(r)
        ws.cell(ws.max_row, 5).number_format = no_format
    for merged in ("A1:A2", "B1:B2", "C1:C2", "D1:D2", "E1:E2", "F1:F2", "G1:J1", "K1:N1"):
        ws.merge_cells(merged)
    wb.save(out := BytesIO())
    return out.getvalue()


BOTH = [1, "010", "경영학과", 4, 202200001, "가", 4_200_000, datetime(2025, 8, 22), 1_500_000, datetime(2025, 9, 19),
        4_300_000, datetime(2026, 2, 20), None, None]
TO_ONLY = [2, "020", "디자인학과", 1, 202600016, "나", None, None, None, None, 4_800_000, datetime(2026, 2, 20), 700_000,
           datetime(2026, 3, 20)]
NEITHER = [3, "090", "경영학과", None, 202600018, "다", *[None] * 8]


def test_two_line_header_is_read_as_one_name_per_column() -> None:
    found = locate(honam_xlsx(BOTH, TO_ONLY), "honam.xlsx", SPEC)
    assert found.headers[4:8] == ["학번", "성명", "From 학기 › 등록금", "From 학기 › 납부일자"]
    assert found.mapping == {
        "student_no": 4, "name": 5, "billed_amount": 6, "paid_date": 7, "scholarship_amount": 8,
        "scholarship_paid_date": 9, "billed_amount__to": 10, "paid_date__to": 11, "scholarship_amount__to": 12,
        "scholarship_paid_date__to": 13}
    assert lacks_terms(SPEC, found.mapping)
    assert missing_required(SPEC, found.mapping) == ["학기"] and not missing_required(SPEC, found.mapping, TERMS)


def test_the_given_terms_fill_a_file_without_a_semester_column() -> None:
    found = locate(honam_xlsx(BOTH, TO_ONLY, NEITHER), "honam.xlsx", SPEC)
    parsed = parse_table(found.table, found.header_idx, found.mapping, SPEC, 100, terms=TERMS)
    assert [(r.label, r.values["student_no"], r.values["semester"], r.values["billed_amount"],
             r.values["scholarship_amount"], str(r.values["scholarship_paid_date"])) for r in parsed.rows] == [
        ("3행 (From)", "202200001", "2025-2", 4_200_000, 1_500_000, "2025-09-19"),
        ("3행 (To)", "202200001", "2026-1", 4_300_000, None, "None"),
        ("4행 (To)", "202600016", "2026-1", 4_800_000, 700_000, "2026-03-20")]
    assert not any(r.errors for r in parsed.rows)


def test_a_file_that_names_its_semesters_ignores_the_given_terms() -> None:
    content = wide_csv("A1,가,2024-2,4000000,2025-08-26,0,,2025-1,4100000,2026-02-20,0,,")
    found = locate(content, "honam.csv", SPEC)
    parsed = parse_table(found.table, found.header_idx, found.mapping, SPEC, 100, terms=TERMS)
    assert [r.values["semester"] for r in parsed.rows] == ["2024-2", "2025-1"]


def test_a_data_row_is_not_taken_for_a_second_header_line() -> None:
    assert two_line_header([["학번", "학기", None, "비고"], ["A1", "2025-2", "4,000", "x"]], 0) is None
    assert two_line_header([["학번", "From 학기", None], [None, "등록금", 4_000_000]], 0) is None
    assert two_line_header([["학번", "학기"], ["A1", "2025-2"]], 0) is None
    assert two_line_header([["학번"]], 0) is None


def test_zero_padded_student_numbers_keep_their_zeros() -> None:
    """A 학번 kept as a number loses its zeros in Excel; the cell format is the only place that still has them."""
    row = [*BOTH[:4], 2200001, *BOTH[5:]]
    for number_format, expected in (("000000000", "002200001"), ("General", "2200001"), ("0", "2200001")):
        found = locate(honam_xlsx(row, no_format=number_format), "honam.xlsx", SPEC)
        parsed = parse_table(found.table, found.header_idx, found.mapping, SPEC, 100, terms=TERMS)
        assert parsed.rows[0].values["student_no"] == expected


def test_describe_shows_names_one_value_and_the_first_rows() -> None:
    shown = locate(honam_xlsx(TO_ONLY, *[BOTH] * 6), "honam.xlsx", SPEC).describe()
    assert shown["columns"][7] == {"index": 7, "header": "From 학기 › 납부일자", "samples": ["2025-08-22"]}  # no time
    assert [r["row"] for r in shown["preview_rows"]] == [3, 4, 5, 6, 7]
    assert shown["preview_rows"][0]["cells"][4:8] == ["202600016", "나", "", ""]
    empty = locate(honam_xlsx(NEITHER), "honam.xlsx", SPEC).describe()
    assert empty["columns"][6]["samples"] == []
