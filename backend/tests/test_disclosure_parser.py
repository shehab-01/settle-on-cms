"""WO-09 공시 대조 parser: synthetic 대학알리미 files in the WO's column layouts (no sample files were supplied).

Ported from settleon-NRF tests/test_disclosure.py; the database side is in test_ieqas_inputs_db.py.
"""

import csv
import io

import openpyxl
import pytest

from ieqas.disclosure.parser import normalize_school_name, parse_disclosure
from ieqas.uploads.reader import UploadError

SCHOOL_COL = 5


def _table(title: str, width: int, header_words: dict[int, str], rows: list[dict[int, object]],
           blank_after_header: bool = False) -> list[list]:
    header = [None] * width
    header[0], header[SCHOOL_COL] = "공시연도", "학교명"
    for col, word in header_words.items():
        header[col] = word
    table = [[title] + [None] * (width - 1), header]
    if blank_after_header:
        table.append([None] * width)
    for r in rows:
        line = [0] * width
        line[0] = "2026"
        for col, v in r.items():
            line[col] = v
        table.append(line)
    return table


def to_xlsx(table: list[list]) -> bytes:
    wb = openpyxl.Workbook()
    for row in table:
        wb.active.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_csv(table: list[list]) -> bytes:
    buf = io.StringIO()
    csv.writer(buf).writerows([["" if v is None else v for v in row] for row in table])
    return buf.getvalue().encode("cp949")


def lang_univ(school: str = "한국대학교", college: bool = False) -> list[list]:
    title = f"2026년 4-바-1. 외국인 유학생 언어능력 현황 ({'전문대학' if college else '대학'})"
    rows = [{SCHOOL_COL: school, 7: 120, 19: 60, 20: 40, 21: 15, 22: 5, 23: 50.0},
            {SCHOOL_COL: "다른대학교", 7: 10, 19: 1, 20: 1, 21: 0, 22: 0, 23: 10.0}]
    return _table(title, 30, {7: "외국인 유학생 수", 20: "TOPIK 4급 이상", 21: "영어트랙", 22: "영어권"}, rows,
                  blank_after_header=college)


def lang_grad(name_campus: str = "한국대학교") -> list[list]:
    rows = [{SCHOOL_COL: "한국대학교", 6: "일반대학원", 25: 30, 35: 12, 36: 10, 37: 2, 38: 0},
            {SCHOOL_COL: name_campus, 6: "경영전문대학원", 25: 10, 35: 4, 36: 3, 37: 1, 38: 0}]
    return _table("2026년 4-바-1. 외국인 유학생 언어능력 현황 (대학원)", 46, {25: "유학생 수", 36: "TOPIK"}, rows)


def drop_univ() -> list[list]:
    return _table("2026년 4-바-2. 외국인 유학생 중도탈락 현황", 21, {7: "재적학생(학위과정)", 14: "중도탈락(학위과정)"},
                  [{SCHOOL_COL: "한국대학교", 7: 200, 14: 12}, {SCHOOL_COL: "다른대학교", 7: 5, 14: 1}])


def drop_grad() -> list[list]:
    return _table("2026년 4-바-2. 외국인 유학생 중도탈락 현황 (대학원)", 25, {7: "재적 석사", 16: "탈락 석사"},
                  [{SCHOOL_COL: "한국대학교", 7: 20, 8: 5, 9: 1, 16: 2, 17: 0, 18: 1}])


# ───────────── parser ─────────────


def test_normalize_school_name() -> None:
    assert normalize_school_name(" 한국 대학교 (본교) ") == "한국대학교"
    assert normalize_school_name("한국대학교_본교") == "한국대학교"
    assert normalize_school_name("한국대학교(세종캠퍼스)") == "한국대학교(세종캠퍼스)"


def test_parse_lang_univ_and_years() -> None:
    p = parse_disclosure(to_xlsx(lang_univ()), "4-1.xlsx")
    assert (p.kind, p.school_level, p.title_year, p.base_year) == ("4-1", "univ", 2026, 2026)
    row = next(r for r in p.rows if r["school"] == "한국대학교")
    assert (row["enrolled"], row["topik"], row["english_track"], row["english_country"]) == (120, 40, 15, 5)


def test_parse_college_skips_blank_row_and_reads_csv() -> None:
    p = parse_disclosure(to_csv(lang_univ(college=True)), "4-1-college.csv")
    assert p.school_level == "college" and len(p.rows) == 2


def test_parse_grad_and_dropout_layouts() -> None:
    g = parse_disclosure(to_xlsx(lang_grad()), "g.xlsx")
    assert (g.school_level, [r["enrolled"] for r in g.rows]) == ("grad", [30, 10])
    d = parse_disclosure(to_xlsx(drop_univ()), "d.xlsx")
    assert (d.kind, d.base_year, d.rows[0]["enrolled"], d.rows[0]["dropped"]) == ("4-2", 2025, 200, 12)
    dg = parse_disclosure(to_xlsx(drop_grad()), "dg.xlsx", school_level="grad_univ")
    assert (dg.school_level, dg.rows[0]["enrolled"], dg.rows[0]["dropped"]) == ("grad_univ", 26, 3)


def test_parse_rejects_unknown_layouts() -> None:
    table = lang_univ()
    with pytest.raises(UploadError, match="열 수가 아닙니다"):
        parse_disclosure(to_xlsx([row + [1, 2] for row in table]), "x.xlsx")
    bad_header = [row[:] for row in table]
    bad_header[1][20] = "한국어"
    bad_header[0][0] = "2026년 언어능력"
    bad_header[1][21] = bad_header[1][22] = None
    with pytest.raises(UploadError, match="머리글"):
        parse_disclosure(to_xlsx(bad_header), "x.xlsx")
    with pytest.raises(UploadError, match="열 구성이 아닙니다"):
        parse_disclosure(to_xlsx(lang_univ()), "x.xlsx", school_level="grad")
