"""Upload cell parsers and header matching (WO-02)."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from ieqas.uploads import values as V
from ieqas.uploads.forms import FORMS
from ieqas.uploads.reader import map_headers, normalize_header, parse_upload


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("TOPIK 5급", ("TOPIK", "5급", None)), ("토픽4급", ("TOPIK", "4급", None)), ("TOEFL 550", ("TOEFL_PBT", None, Decimal(550))),
     ("TOEFL IBT 72", ("TOEFL_IBT", None, Decimal(72))), ("iBT 3.5", ("TOEFL_IBT", None, Decimal("3.5"))),
     ("CBT 200", ("TOEFL_CBT", None, Decimal(200))), ("IELTS 6.0", ("IELTS", None, Decimal("6.0"))),
     ("CEFR B2", ("CEFR", "B2", None)), ("NEW TEPS 330", ("NEW_TEPS", None, Decimal(330))),
     ("TEPS 610점", ("TEPS", None, Decimal(610))), ("미취득", ("NONE", None, None)),
     ("사회통합프로그램 4단계", ("KIIP", None, None))],
)
def test_parse_test(raw: str, expected: tuple) -> None:
    assert V.parse_test(raw) == expected


@pytest.mark.parametrize(
    ("raw", "grade"),
    [("TOPIK 4", "4급"), ("TOPIK II 4급", "4급"), ("TOPIK 3급(125점)", "3급"), ("TOPIK 4등급", "4급"),
     ("TOPIK 185", None), ("TOPIK II 124", None), ("TOPIK 150", None), ("TOPIK 5점", None), ("TOPIK 7급", None),
     ("TOPIK 9", None), ("TOPIK", None)],
)
def test_topik_points_are_not_a_grade(raw: str, grade: str | None) -> None:
    assert V.parse_test(raw) == ("TOPIK", grade, None)


@pytest.mark.parametrize(
    ("test", "grade", "problem"),
    [("TOPIK 4급", "", None), ("TOPIK", "4급", None), ("TOPIK 185", "4급", None), ("TOPIK", "2급(145점)", None),
     ("TOPIK 185", "", "등급(예: TOPIK 4급"), ("TOPIK", "156", "읽을 수 없습니다: 156"), ("TOPIK", "합격", "읽을 수 없습니다"),
     ("CEFR", "B2", None)],
)
def test_form2_refuses_a_topik_row_without_a_clear_grade(test: str, grade: str, problem: str | None) -> None:
    csv = f"학번,구분,언어능력시험,등급,성적취득일자\nD1,신입,{test},{grade},2025-11-16\n".encode()
    errors = parse_upload(csv, "a.csv", FORMS["2"], row_limit=100).rows[0].errors
    assert (problem in errors[0]) if problem else not errors


def test_parse_test_unknown() -> None:
    with pytest.raises(ValueError, match="시험명을 알 수 없습니다"):
        V.parse_test("JLPT N2")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("1.한국어트랙-비예체능계열", "한국어 비예체능"), ("2", "한국어 예체능"), ("한국어 예체능", "한국어 예체능"),
     ("1 한국어-비예체능", "한국어 비예체능"), ("3.영어트랙", "영어트랙")],
)
def test_entry_track(raw: str, expected: str) -> None:
    assert V.to_entry_track(raw) == expected


@pytest.mark.parametrize(("raw", "expected"), [("⑤", 5), ("⑤-① 어학연수기관", 5), ("9", 9), (10, 10), ("10번", 10)])
def test_claim_code(raw, expected: int) -> None:
    assert V.to_claim_code(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("2025-05-29", date(2025, 5, 29)), ("2025.5.9", date(2025, 5, 9)), ("20250529", date(2025, 5, 29)),
     ("2025년 5월 29일", date(2025, 5, 29)), (datetime(2025, 5, 29), date(2025, 5, 29)),
     ("2025-05-29 00:00:00", date(2025, 5, 29)), (None, None)],
)
def test_dates(raw, expected) -> None:
    assert V.to_date(raw) == expected


def test_bad_values() -> None:
    with pytest.raises(ValueError, match="없는 날짜"):
        V.to_date("2025-02-30")
    with pytest.raises(ValueError, match="정수가 아닙니다"):
        V.to_int("4500000.5")
    with pytest.raises(ValueError, match="Y 또는 N"):
        V.to_bool("아마")
    with pytest.raises(ValueError, match="학교유형"):
        V.to_program_level("대학원대학")


def test_numbers_minutes_terms() -> None:
    assert V.to_int("4,500,000") == 4_500_000 and V.to_int(4500000.0) == 4_500_000
    assert [V.to_minutes(v) for v in ("60", "60분", "1시간", "1시간 30분", 90)] == [60, 60, 60, 90, 90]
    assert V.to_term("2025년도 2학기") == "2025-2" and V.to_admission_kind("편입생") == "편입"
    assert V.to_status("미등록") == "제적"


def test_official_roster_headers_map_to_columns() -> None:
    assert normalize_header("8) 성적취득일자\n(yyyy-mm-dd)") == "성적취득일자"
    assert normalize_header("10) 비고(소명자) (선택)") == "비고(소명자)"
    headers = ["1) 연번", "2) 연도/학기", "3) 성명", "4) 국적", "5) 계열(학과)", "6) 학번", "7) 입학유형",
               "8) 성적취득일자\n(yyyy-mm-dd)", "9) 언어능력시험", "10) 비고(소명자) (선택)", "11) 기타 소명사유"]
    mapping, ignored = map_headers(headers, FORMS["2"])
    assert {k: headers[i] for k, i in mapping.items()} == {
        "name": "3) 성명", "student_no": "6) 학번", "test_date": "8) 성적취득일자\n(yyyy-mm-dd)",
        "test": "9) 언어능력시험", "claim_code": "10) 비고(소명자) (선택)", "other_reason": "11) 기타 소명사유"}
    assert "1) 연번" in ignored


def test_unparseable_cell_is_reported_once() -> None:
    csv = "학번,구분,언어능력시험,성적취득일자\nD1,신입,TOPIK 4급,어제\nD2,신입,TOPIK 4급,\n".encode("utf-8")
    parsed = parse_upload(csv, "lang.csv", FORMS["2"], row_limit=100)
    bad, empty = parsed.rows
    assert len(bad.errors) == 1 and bad.errors[0].startswith("성적취득일자: ")
    assert empty.errors == ["성적취득일자가 필요합니다"]


def test_dropout_claim_gpa_and_percent_values() -> None:
    assert [V.to_dropout_claim(v) for v in ("1", "1. 2학기 미만 수료자", "편입·재입학", "3. 기타", "②")] == [1, 1, 2, 3, 2]
    assert [V.to_gpa(v) for v in ("3.2", "C+", "b0", 2, "A+")] == ["3.2", "C+", "B", "2", "A+"]
    assert V.to_percent("92.5%") == Decimal("92.5")
    for parse, bad in ((V.to_dropout_claim, "4"), (V.to_gpa, "5.0"), (V.to_gpa, "E"), (V.to_percent, "120")):
        with pytest.raises(ValueError):
            parse(bad)


def test_form_4_and_8_rows() -> None:
    form4 = "학번,성명,출석률(%),평균학점,기준 학기\nE1,가,92.5,C+,2026년도 1학기\nE2,나,101,3.0,\n".encode()
    rows = parse_upload(form4, "f4.csv", FORMS["4"], row_limit=100).rows
    assert rows[0].values["gpa"] == "C+" and rows[0].values["attendance_rate"] == Decimal("92.5") and not rows[0].errors
    assert rows[1].errors and rows[1].errors[0].startswith("출석률(%): ")

    # The 02 template's C-1 소명자 headers.
    form8 = ("1) 연번,2) 연도/학기,3) 성명,4) 국적,5) 학과,6) 학번,7) 소명내용,8) 기타사유\n"
             "1,2025년도 1학기,가,베트남,경영,D1,1. 2학기 미만 수료자,\n2,2025년도 2학기,나,중국,경영,D2,3,\n").encode()
    parsed = parse_upload(form8, "f8.csv", FORMS["8"], row_limit=100)
    assert [(r.values["student_no"], r.values["term"], r.values["claim_code"]) for r in parsed.rows] == [
        ("D1", "2025-1", 1), ("D2", "2025-2", 3)]
    assert parsed.rows[1].warnings == ["소명내용 3(기타)은 기타사유를 적어야 위원회가 심의할 수 있습니다"]


def test_language_claim_code_must_fit_the_scope() -> None:
    csv = "학번,구분,언어능력시험,성적취득일자,소명코드\nA,재학,,,⑩\nB,신입,,,⑩\n".encode()
    bad, good = parse_upload(csv, "f2.csv", FORMS["2"], row_limit=100).rows
    assert bad.errors == ["재학 소명 코드는 1~9입니다: 10"] and not good.errors


@pytest.mark.parametrize("code", sorted(FORMS))
def test_every_template_reads_back(code: str) -> None:
    from ieqas.uploads.templates import template_workbook

    parsed = parse_upload(template_workbook(code), f"form{code}.xlsx", FORMS[code], row_limit=100)
    assert set(parsed.mapping) == {c.key for c in FORMS[code].columns if c.in_template}
    assert parsed.rows == []  # the 예시 row is skipped


@pytest.mark.parametrize("name", ["broken.xlsx", "broken.xls"])
def test_unreadable_file_is_an_upload_error(name: str) -> None:
    """Not a spreadsheet: the user gets a message, not a server error (LibreOffice may read it as text)."""
    from ieqas.uploads.reader import UploadError

    with pytest.raises(UploadError, match="열 수 없습니다|머리글 행을 찾지 못했습니다"):
        parse_upload(b"not a spreadsheet", name, FORMS["6"], 100)
