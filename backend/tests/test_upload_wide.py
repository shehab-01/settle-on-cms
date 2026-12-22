"""WO-17 / X-02 가로 펼침 변환 — TC-19 (From·To 학기 → 학생·학기 행)."""

from ieqas.uploads.forms import FORMS
from ieqas.uploads.reader import locate, parse_table, parse_upload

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
