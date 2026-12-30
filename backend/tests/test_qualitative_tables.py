"""별첨1 표 입력 (WO-33, 2-1): what is stored, what counts as empty, the 자동계산, the workbook and the report. No database."""

from __future__ import annotations

import re
import warnings
import zipfile
from io import BytesIO

import pytest
from openpyxl import load_workbook

from api.services import form_xlsx
from ieqas.forms import template_path
from ieqas.qualitative import CODES, State, indicators, state_of, tables
from ieqas.qualitative.printed import Written, headings, same
from ieqas.qualitative.tables import Rule, TableError, clean, missing, percent, printed, whole
from ieqas.reports.filled_form import FilledForm
from ieqas.rules.loader import load_table_cells
from ieqas.tools import libreoffice
from tests.report_files import lines
from tests.report_files import tables as report_tables
from tests.test_qualitative import doc, p
from tests.test_report_new import body_of

RULE = Rule(True, "학칙 제40조")
BUDGET = {"basis": "1", "staff": "3.5", "students": "282", "office": "320,000,000", "total": "150000000000",
          "items": [{"planned": "180000000", "spent": "171000000"}, {"planned": "60000000", "spent": "52500000"},
                    {"planned": "80000000", "spent": "66400000"}]}
FIRST, SECOND = [("한국어 튜터링", 48), ("학습 멘토링", 35), ("TOPIK 대비반", 62)], [("한국어 튜터링", 52), ("멘토링", 40)]


def programs(first=FIRST, second=SECOND, **kwargs) -> dict:
    return {"basis": "2", "enrolled": ["", "296"], "terms": [
        {"students": n, "programs": [{"name": name, "count": str(c)} for name, c in rows]}
        for n, rows in (("282", first), ("296", second))], **kwargs}


def many(n: int) -> list[tuple]:
    return [(f"프로그램 {i}", i) for i in range(1, n + 1)]


# ───────────── what is stored ─────────────


def test_numbers_are_kept_as_typed_and_only_numbers() -> None:
    kept = clean("1-1", BUDGET)
    assert (kept["staff"], kept["office"], kept["items"][0]["name"]) == ("3.5", "320000000", "인건비")
    assert clean("1-1", kept) == kept
    assert clean("1-1", {"staff": "007.", "students": "0"})["staff"] == "7"
    for wrong in ({"staff": "3.555"}, {"students": "3.5"}, {"total": "-1"}, {"office": "약 3억"}, {"total": "1" * 16}):
        with pytest.raises(TableError):
            clean("1-1", wrong)
    with pytest.raises(TableError):
        clean("2-2", {"terms": [{"programs": [{"name": "가"}] * 51}]})


def test_an_empty_table_is_not_stored() -> None:
    for code in CODES:
        assert clean(code, whole(code, {})) == clean(code, None) == {}
        assert clean(code, {"basis": 3, "items": "x", "terms": [None, 1], "enrolled": 5, "other": "y"}) == {}
    rows = [{"name": ""}, {"name": " 상담 ", "count": ""}, {}]
    assert clean("2-3", {"terms": [{"programs": rows}]})["terms"][0]["programs"] == [{"name": "상담", "count": ""}]


def test_the_year_after_gets_the_names_without_the_numbers() -> None:
    more = {**BUDGET, "items": [*BUDGET["items"], {"name": "장비비", "planned": "5", "spent": "4"}]}
    names = tables.names_of("1-1", more)
    assert [r["name"] for r in names["items"]][3:] == ["장비비"] and not re.search(r"\d", str(names))
    assert tables.names_of("1-1", BUDGET) == {}
    assert [r["name"] for r in tables.names_of("2-2", programs())["terms"][1]["programs"]] == ["한국어 튜터링", "멘토링"]


# ───────────── 완료 ─────────────


@pytest.mark.parametrize(("code", "form", "rule", "n"), [
    ("1-1", {}, RULE, 11), ("1-1", BUDGET, Rule(), 0), ("1-1", {**BUDGET, "basis": ""}, RULE, 1),
    ("1-1", {**BUDGET, "items": [*BUDGET["items"], {"name": "장비비"}]}, RULE, 2),
    ("1-1", {**BUDGET, "items": [*BUDGET["items"], {"name": ""}]}, RULE, 0),
    ("1-1", {**BUDGET, "students": "0"}, RULE, 0),
    ("2-3", {}, Rule(), 8), ("2-2", {}, Rule(), 9), ("2-2", programs(), RULE, 0), ("2-3", programs(), Rule(), 0),
    ("2-2", programs(), Rule(), 1), ("2-2", programs(), Rule(True, " "), 1), ("2-2", programs(), Rule(False), 0),
    ("2-3", programs(basis="1"), Rule(), 1), ("2-3", programs(basis=""), Rule(), 1), ("2-3", programs(second=[]), Rule(), 2),
    ("2-3", programs(second=[("상담", "")]), Rule(), 1), ("1-2", {}, Rule(), 0), ("3-3", None, Rule(), 0),
])
def test_the_empty_places(code, form, rule, n) -> None:
    assert missing(code, form, rule) == n


def test_the_state_needs_the_table_too() -> None:
    of = {"not_applicable": False, "reason": "", "done": True, "has_content": True, "files": 0}
    assert (state_of(**of), state_of(**of, missing=1)) == (State.DONE, State.WRITING)
    assert state_of(**{**of, "not_applicable": True, "reason": "없음"}, missing=9) == State.NOT_APPLICABLE


def test_the_percentages_are_rounded_as_excel_does() -> None:
    assert [str(percent(*x)) for x in (("3.5", "282"), ("1", "3"), ("1", "800"), ("1005", "100000"), ("0", "5"))] == [
        "1.24", "33.33", "0.13", "1.01", "0.00"]
    assert percent("5", "0") is percent("", "5") is percent("5", "") is None
    assert str(percent("145", "282", 1)) == "51.4"


# ───────────── the workbook ─────────────


def filled(typed: dict) -> bytes:
    form = FilledForm({}, {}, [], [])
    for code, (table, rule) in typed.items():
        made = tables.fill(code, table, rule, load_table_cells(2026)[code])
        for name in ("cells", "results", "formulas", "amounts"):
            getattr(form, name).update(getattr(made, name))
        form.inserted += made.inserted
    return form_xlsx.write(template_path("new", 2026), form)


def book(content: bytes, **kwargs):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        return load_workbook(BytesIO(content), **kwargs)


def sheet(wb, code: str):
    return wb[load_table_cells(2026)[code]["sheet"]]


def test_the_places_are_those_of_the_form() -> None:
    wb = book(template_path("new", 2026).read_bytes())
    for code in tables.CODES:
        at, ws = load_table_cells(2026)[code], sheet(wb, code)
        choices = {str(v.sqref): [c.strip() for c in v.formula1.strip('"').split(",")] for v in ws.data_validations.dataValidation}
        assert choices[at["basis"]] == list(at["basis_options"].values())
        for option, day in (("1", "2025.10.1."), ("2", "2026.4.1.")):
            if code in tables.PROGRAMS:
                cell = at["enrolled"][int(option) - 1]
                assert day in ws[f"{cell[0]}{int(cell[1:]) - 1}"].value
        for place in at.get("terms", ()):
            end = place["last"] + 1
            assert ws[f"C{end}"].value.startswith("소 계") and ws[f"F{end}"].value == f"=E{end}/D{place['first']}"
    a1 = sheet(wb, "1-1")
    assert [a1[c].value for c in ("B21", "B22", "B23", "E5", "D16")] == [
        *tables.ITEMS, "=ROUND(C5/D5*100,2)", "=ROUND(B16/C16*100,2)"]


def test_the_sheets_are_filled() -> None:
    content = filled({"1-1": (BUDGET, RULE), "2-2": (programs(), RULE), "2-3": (programs(), Rule())})
    now, was = book(content), book(template_path("new", 2026).read_bytes())
    values = book(content, data_only=True)
    a1, b2, b3 = (sheet(now, c) for c in tables.CODES)
    assert [a1[c].value for c in ("B5", "C5", "D5", "B16", "C16", "C21", "D23")] == [
        "선택1: 2026.4.1. 기준", 3.5, 282, 320000000, 150000000000, 180000000, 66400000]
    assert {a1[c].number_format for c in ("B16", "C16", "C21", "D23")} == {"#,##0"} and a1["C5"].number_format == "General"
    assert [sheet(values, "1-1")[c].value for c in ("E5", "D16", "E21", "E22", "E23")] == [1.24, 0.21, 95, 87.5, 83]
    assert [b2[c].value for c in ("B6", "C6", "C12", "D12", "B13", "C15", "E17", "C18", "C19", "D15", "D20", "C24")] == [
        "Y", "학칙 제40조", None, 296, "선택2", "한국어 튜터링", 62, None, "소 계 ( 3 )개", 282, 296, "소 계 ( 2 )개"]
    assert (b3["D7"].value, b3["B8"].value, b3["C14"].value, b3["D15"].value) == (296, "선택2", "소 계 ( 3 )개", 296)
    v = sheet(values, "2-2")
    assert (v["E19"].value, round(v["F19"].value, 4), v["E24"].value) == (145, round(145 / 282, 4), 92)
    for ws in was:  # nothing moved, and the formulas are the form's
        assert ws.merged_cells.ranges == now[ws.title].merged_cells.ranges
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("="):
                    assert now[ws.title][c.coordinate].value == c.value
    assert "xl/calcChain.xml" in zipfile.ZipFile(BytesIO(content)).namelist()


def test_no_rule_is_an_n_without_a_text() -> None:
    b2 = sheet(book(filled({"2-2": ({}, Rule(False, "예전 글"))})), "2-2")
    assert (b2["B6"].value, b2["C6"].value, b2["C19"].value) == ("N", None, "소 계 (   )개")
    assert sheet(book(filled({"2-2": ({}, Rule())})), "2-2")["B6"].value is None


LONG = {"1-1": ({**BUDGET, "items": [*BUDGET["items"], {"name": "장비비", "planned": "1000", "spent": "900"},
                                     {"name": "회의비", "planned": "300", "spent": "100"}]}, RULE),
        "2-2": (programs(many(7), many(6)), RULE), "2-3": (programs(many(4), many(5)), Rule())}


def test_more_rows_push_the_rest_down() -> None:
    content = filled(LONG)
    now, was = book(content), book(template_path("new", 2026).read_bytes())
    a1, b2, b3 = (sheet(now, c) for c in tables.CODES)
    o1, o2, o3 = (sheet(was, c) for c in tables.CODES)
    assert [a1[f"B{r}"].value for r in range(21, 27)] == [*tables.ITEMS, "장비비", "회의비", o1["B24"].value]
    assert a1["E25"].value == "=ROUND(D25/C25*100,2)" and a1["H28"].value == o1["H26"].value
    assert (a1["C25"].border.bottom.style, a1["C23"].border.bottom.style) == (
        o1["C23"].border.bottom.style, o1["C22"].border.bottom.style)
    assert "H28:J34" in {r.coord for r in a1.merged_cells.ranges} and "H26:J32" not in {r.coord for r in a1.merged_cells.ranges}

    # B-2: 3 more rows in the first term, 2 in the second
    assert [b2[c].value for c in ("C21", "C22", "D15", "B23", "D23", "C28", "C29")] == [
        "프로그램 7", "소 계 ( 7 )개", 282, "2026년도 1학기", 296, "프로그램 6", "소 계 ( 6 )개"]
    assert b2["E22"].value == "=" + "+".join(f"E{r}" for r in range(15, 22)) and b2["F22"].value == "=E22/D15"
    assert b2["E29"].value == "=" + "+".join(f"E{r}" for r in range(23, 29)) and b2["F29"].value == "=E29/D23"
    ranges = {r.coord for r in b2.merged_cells.ranges}
    assert {"B15:B22", "D15:D22", "H15:H22", "B23:B29", "D23:D29", "H32:P34", "B8:F9", "C6:F6"} <= ranges
    assert len(ranges) == len(o2.merged_cells.ranges) and b2["B30"].value == o2["B25"].value
    assert b2["C21"].border.left.style == o2["C18"].border.left.style and b2.row_dimensions[21].height == o2.row_dimensions[18].height
    assert now.defined_names is not None and b2.print_area.replace("$", "").endswith("A1:R31")
    assert [b3[c].value for c in ("C13", "C14", "C19", "C20", "E20")] == [
        "프로그램 4", "소 계 ( 4 )개", "프로그램 5", "소 계 ( 5 )개", "=E15+E16+E17+E18+E19"]
    made = zipfile.ZipFile(BytesIO(content))
    assert "xl/calcChain.xml" not in made.namelist()
    assert b"calcChain" not in made.read("[Content_Types].xml") + made.read("xl/_rels/workbook.xml.rels")


def test_the_notes_and_shapes_stand_above_the_added_rows() -> None:
    """They keep their place when rows are inserted, so they must not be below."""
    made = zipfile.ZipFile(template_path("new", 2026))
    sheets = book(template_path("new", 2026).read_bytes()).sheetnames
    for code, first in (("1-1", 24), ("2-2", 19), ("2-3", 14)):
        rels = made.read(f"xl/worksheets/_rels/sheet{sheets.index(load_table_cells(2026)[code]['sheet']) + 1}.xml.rels").decode()
        for part in re.findall(r'Target="\.\./(drawings/[^"]+)"', rels):
            rows = re.findall(r"<(?:x:Row|xdr:row)>(\d+)<", made.read(f"xl/{part}").decode())
            assert rows and max(map(int, rows)) + 1 < first


@pytest.mark.skipif(libreoffice.find_soffice() is None, reason="LibreOffice is not installed")
def test_the_formulas_give_what_we_wrote(tmp_path) -> None:
    (tmp_path / "a.xlsx").write_bytes(content := filled(LONG))
    (done,) = libreoffice.recalculate([tmp_path / "a.xlsx"], tmp_path / "out")
    ours, theirs = book(content, data_only=True), book(done.read_bytes(), data_only=True)
    for code, refs in (("1-1", ("E5", "D16", "E21", "E23", "E24", "E25")), ("2-2", ("E22", "F22", "E29", "F29")),
                       ("2-3", ("E14", "F14", "E20", "F20"))):
        for ref in refs:
            assert sheet(ours, code)[ref].value == pytest.approx(sheet(theirs, code)[ref].value), (code, ref)


# ───────────── the report ─────────────


@pytest.mark.parametrize("school", ["univ4", "college", "grad_univ"])
def test_the_headings_are_those_of_the_form(school) -> None:
    listed = {i["code"]: headings(i) for i in indicators(school, 2026)}
    found = {code: printed(code, form, 2026, school) for code, form in (("1-1", BUDGET), ("2-2", programs()), ("2-3", programs()))}
    assert [len(f) for f in found.values()] == [3, 1, 1]
    assert all(same(title) in listed[code] for code, made in found.items() for title in made)


def test_the_report_has_the_same_numbers() -> None:
    root = body_of({"1-1": Written(doc(p("조직 설명"), p("국제업무담당조직 예산 비율"), p("예산 설명")),
                                   tables=printed("1-1", BUDGET, 2026, "univ4")),
                    "2-2": Written(doc(p("운영 설명")), tables=printed("2-2", programs(), 2026, "univ4"))})
    found = lines(root)
    order = [found.index(t) for t in ("조직 설명", "- 국제업무담당조직 예산 비율", "예산 설명",
                                      "- 학위과정 투입 국제전담인력 비율", "※ 2026.4.1. 기준", "- 국제업무담당조직 예산투입 현황")]
    assert order == sorted(order) and found.count("- 국제업무담당조직 예산 비율") == 1
    flat = [" ".join(t.values()) for t in report_tables(root)]
    assert any("3.5" in t and "282" in t and "1.24" in t for t in flat)
    assert any("320,000,000" in t and "0.21" in t for t in flat)
    assert any("180,000,000" in t and "95.00%" in t and "산출내역" in t for t in flat)
    assert any("한국어 튜터링" in t and "소 계( 3 )개" in t and "51.4" in t and "31.1" in t for t in flat)


def test_nothing_typed_prints_no_table() -> None:
    for code in CODES:
        assert printed(code, {}, 2026, "univ4") == {} == printed(code, {"basis": "1"}, 2026, "univ4")
