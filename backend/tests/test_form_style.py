"""WO-34, 4: the colours and headings of the 지표 screens are the official workbooks' own. frontend/src/data/form-style.json
is the one place they are set; when the forms change, this test says which part to read again."""

from __future__ import annotations

import colorsys
import json
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest
from openpyxl import load_workbook

BACKEND = Path(__file__).resolve().parents[1]
STYLE = BACKEND.parent / "frontend" / "src" / "data" / "form-style.json"
TRACKS = ("new", "monitoring", "survey")
SHEET = {"tuition": "등록금", "lang_new": "신입", "lang_enrolled": "재학", "law_edu": "법령", "dropout": "탈락"}
COLOR_OF = {"tuition": "tuition", "lang_new": "language", "lang_enrolled": "language", "law_edu": "law", "dropout": "dropout"}

pytestmark = pytest.mark.skipif(not STYLE.exists(), reason="the frontend is not next to the backend here")


def squeeze(text) -> str:
    return re.sub(r"\s+", "", str(text or ""))


class Book:
    def __init__(self, track: str) -> None:
        self.wb = load_workbook(BACKEND / f"ieqas/forms/templates/{track}_2026.xlsx")
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        scheme = ElementTree.fromstring(self.wb.loaded_theme).find(".//a:clrScheme", ns)
        named = {e.tag.split("}")[1]: e[0].get("lastClr") or e[0].get("val") for e in scheme}
        self.theme = [named[k] for k in ("lt1", "dk1", "lt2", "dk2", *(f"accent{i}" for i in range(1, 7)))]

    def sheet(self, word: str):
        return next((ws for ws in self.wb if word in ws.title), None)

    def color(self, cell) -> str | None:
        if cell.fill.fill_type != "solid":
            return None
        c = cell.fill.fgColor
        if c.type == "rgb":
            return "#" + c.rgb[2:]
        base = self.theme[c.theme]
        hue, light, sat = colorsys.rgb_to_hls(*(int(base[i:i + 2], 16) / 255 for i in (0, 2, 4)))
        light = light * (1 + c.tint) if c.tint < 0 else light * (1 - c.tint) + c.tint
        return "#" + "".join(f"{round(v * 255):02X}" for v in colorsys.hls_to_rgb(hue, light, sat))


@pytest.fixture(scope="module")
def style() -> dict:
    return json.loads(STYLE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module", params=TRACKS)
def book(request) -> Book:
    return Book(request.param)


def find(ws, text: str):
    """The cells in the form's own columns (A–M) that say `text`; the guide at the right repeats some of them."""
    return [c for row in ws.iter_rows(max_col=13) for c in row if squeeze(c.value) == squeeze(text)]


def test_the_lists_have_the_forms_headings_in_its_colour(style, book) -> None:
    seen = 0
    for key, bands in style["lists"].items():
        ws = book.sheet(SHEET[key])
        if ws is None:  # 실태조사 has no 중도탈락률
            assert key == "dropout"
            continue
        first = next(c for c in find(ws, "1) 연번") if c.column == 2)
        wanted = [squeeze("".join(column)) for band in bands for column in band["columns"]]
        cells = [ws.cell(first.row, 2 + i) for i in range(len(wanted))]
        assert [squeeze(c.value) for c in cells] == wanted, (key, ws.title)
        after = squeeze(ws.cell(first.row, 2 + len(wanted)).value)
        assert not re.match(r"\d+\)", after) or after.startswith("1)"), (key, after)  # no column left out
        assert {book.color(c) for c in cells} == {style["colors"][COLOR_OF[key]]["list"]}, key
        at = 2
        for band in bands:
            if key != "dropout":  # its list has no title band, only the line "■ 소명자 (…)" over it
                title = find(ws, band["title"])
                assert [c.column for c in title] == [at], band["title"]
                merged = next(r for r in ws.merged_cells.ranges if title[0].coordinate in r)
                assert merged.size["columns"] == len(band["columns"]), band["title"]
            at += len(band["columns"])
        seen += 1
    assert seen >= 4


def test_the_value_tables_have_the_forms_colours(style, book) -> None:
    heads = {"tuition": {"head": "외국인 값(단위 : 천원)", "second": "내국인 값(단위 : 천원)"},
             "lang_new": {"head": "1-1) 학위과정"}, "lang_enrolled": {"head": "1-1) 학위과정"},
             "law_edu": {"head": "2) 교육프로그램명"}, "dropout": {"head": "중도탈락 학생수"}}
    for key, texts in heads.items():
        ws = book.sheet(SHEET[key])
        for part, text in texts.items():
            cells = find(ws, text) if ws is not None else []
            cells = [c for c in cells if c.column < 8]
            assert cells or key == "dropout", (key, text)
            assert {book.color(c) for c in cells} <= {style["colors"][COLOR_OF[key]][part]}, (key, part)


def test_the_qualitative_tables_have_the_forms_colours(style) -> None:
    book, colors = Book("new"), style["colors"]["qualitative"]
    used = {book.color(c) for name in ("A-1", "B-2", "B-3") for row in book.sheet(name).iter_rows(max_col=9) for c in row}
    assert {colors["head"], colors["second"]} <= used
