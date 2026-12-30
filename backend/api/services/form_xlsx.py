"""Write values into the 재단's 02 workbook without opening it in a spreadsheet library (WO-31, 별첨1).

The form holds drawings, comments and print settings that openpyxl would drop or rewrite, and "표는 절대 편집 불가". So only
the parts that change are edited, as XML: the sheets, the shared strings, a few date styles and the recalculation flag. All
other parts are copied byte for byte.

A 명단 longer than the form's table goes on at the bottom in the same style (재단 회신 Q8). Nothing is moved: the lists
are the last thing in their columns, and the guide beside them keeps its place.
"""

from __future__ import annotations

import copy
import io
import re
import zipfile
from collections import Counter
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from lxml import etree

from api.services.report_hwpx import UNWRITABLE
from ieqas.reports.filled_form import Cells, FilledForm, Roster, Value

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
N = f"{{{MAIN}}}"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"
WORKBOOK, STRINGS, STYLES = "xl/workbook.xml", "xl/sharedStrings.xml", "xl/styles.xml"
DATE_FORMAT = "yyyy\\-mm\\-dd"  # what the form's headers ask for; its 예시 row follows the language of the PC
LAST_COLUMN = 40  # none of the forms' lists goes this far right
EPOCH = date(1899, 12, 30)


def _parse(content: bytes):
    return etree.fromstring(content, etree.XMLParser(resolve_entities=False, no_network=True))


def _bytes(root) -> bytes:
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _split(ref: str) -> tuple[str, int]:
    column, row = re.fullmatch(r"([A-Z]+)(\d+)", ref).groups()
    return column, int(row)


def _index(column: str) -> int:
    n = 0
    for c in column:
        n = n * 26 + ord(c) - 64
    return n


def _sheet_parts(book, rels) -> dict[str, str]:
    targets = {r.get("Id"): r.get("Target") for r in rels}
    return {s.get("name"): f"xl/{targets[s.get(f'{{{REL}}}id')].removeprefix('/xl/')}" for s in book.iter(f"{N}sheet")}


class _Strings:
    def __init__(self, root) -> None:
        self.root, self.added, self.seen = root, 0, {}

    def add(self, text: str) -> int:
        self.added += 1
        if text not in self.seen:
            self.seen[text] = len(self.root)
            t = etree.SubElement(etree.SubElement(self.root, f"{N}si"), f"{N}t")
            t.text = text
            if text != text.strip() or "\n" in text:
                t.set(SPACE, "preserve")
        return self.seen[text]

    def close(self) -> None:
        self.root.set("uniqueCount", str(len(self.root)))
        self.root.set("count", str(int(self.root.get("count") or 0) + self.added))


class _Styles:
    """The form's cell styles, with a copy where a value needs a date format or a long text has to start at the left."""

    def __init__(self, root) -> None:
        self.root, self.formats, self.made = root, root.find(f"{N}cellXfs"), {}

    def _copy(self, style: str, kind: str, change) -> str:
        if (style, kind) not in self.made:
            made = copy.deepcopy(self.formats[int(style)])
            change(made)
            self.formats.append(made)
            self.formats.set("count", str(len(self.formats)))
            self.made[(style, kind)] = str(len(self.formats) - 1)
        return self.made[(style, kind)]

    def as_date(self, style: str) -> str:
        def change(xf) -> None:
            xf.set("numFmtId", self._date_format())
            xf.set("applyNumberFormat", "1")
        return self._copy(style, "date", change)

    def _date_format(self) -> str:
        formats = self.root.find(f"{N}numFmts")
        if formats is None:
            formats = etree.Element(f"{N}numFmts")
            self.root.insert(0, formats)
        found = next((f for f in formats if f.get("formatCode") == DATE_FORMAT), None)
        if found is None:
            number = max((int(f.get("numFmtId")) for f in formats), default=163) + 1
            found = etree.SubElement(formats, f"{N}numFmt", {"numFmtId": str(max(number, 164)), "formatCode": DATE_FORMAT})
            formats.set("count", str(len(formats)))
        return found.get("numFmtId")

    def at_left(self, style: str) -> str:
        def change(xf) -> None:
            alignment = xf.find(f"{N}alignment")
            if alignment is None:
                alignment = etree.Element(f"{N}alignment")
                xf.insert(0, alignment)
            alignment.set("horizontal", "left")
            xf.set("applyAlignment", "1")
        return self._copy(style, "left", change)


def _width(text: str) -> int:
    """Roughly, in the unit of a column's width: a Korean letter takes two."""
    return sum(2 if ord(c) > 0x2000 else 1 for c in text)


class _Sheet:
    def __init__(self, root, strings: _Strings, styles: _Styles) -> None:
        self.root, self.strings, self.styles = root, strings, styles
        self.data = root.find(f"{N}sheetData")
        self.rows = {int(r.get("r")): r for r in self.data}
        self.columns = {i: c for c in root.iter(f"{N}col")
                        for i in range(int(c.get("min")), min(int(c.get("max")), LAST_COLUMN) + 1)}

    def cell(self, ref: str):
        column, row = _split(ref)
        return next((c for c in self.rows.get(row, ()) if c.get("r") == ref), None)

    def _row(self, number: int, like: int):
        if number in self.rows:
            return self.rows[number]
        row = etree.Element(f"{N}row", {"r": str(number)})
        for name in ("ht", "customHeight"):
            if (value := self.rows[like].get(name)) is not None:
                row.set(name, value)
        after = [n for n in self.rows if n < number]
        self.data.insert(self.data.index(self.rows[max(after)]) + 1 if after else 0, row)
        self.rows[number] = row
        return row

    def make(self, ref: str, style: str, like: int):
        """The cell, added in its place when the row does not have it."""
        if (found := self.cell(ref)) is not None:
            return found
        column, number = _split(ref)
        row = self._row(number, like)
        row.attrib.pop("spans", None)  # optional; it would no longer be true
        cell = etree.Element(f"{N}c", {"r": ref, "s": style})
        place = sum(1 for c in row if _index(_split(c.get("r"))[0]) < _index(column))
        row.insert(place, cell)
        return cell

    def put(self, cell, value: Value) -> None:
        for child in [c for c in cell if c.tag != f"{N}f"]:
            cell.remove(child)
        cell.attrib.pop("t", None)
        if value is None or value == "":
            return
        v = etree.SubElement(cell, f"{N}v")
        if isinstance(value, bool):
            cell.set("t", "b")
            v.text = "1" if value else "0"
        elif isinstance(value, date):
            cell.set("s", self.styles.as_date(cell.get("s", "0")))
            v.text = str((value - EPOCH).days)
        elif isinstance(value, int | Decimal):
            v.text = format(value, "f") if isinstance(value, Decimal) else str(value)
        else:
            cell.set("t", "s")
            v.text = str(self.strings.add(UNWRITABLE.sub("", value)))

    def grow(self, last: int) -> None:
        dimension = self.root.find(f"{N}dimension")
        start, _, end = dimension.get("ref").partition(":")
        column, row = _split(end or start)
        if last > row:
            dimension.set("ref", f"{start}:{column}{last}")


class _Table:
    """The form's own 명단 table: its last row, and the style of each column for the rows added below it."""

    def __init__(self, sheet: _Sheet, first: int, columns: str) -> None:
        self.sheet, self.first, self.columns = sheet, first, columns
        last = first
        if sheet.cell(f"{columns[0]}{first}") is None and sheet.cell(f"{columns[0]}{first + 1}") is not None:
            last += 1  # 신규인증 언어능력(신입): 재단 left the first row without cells
        while sheet.cell(f"{columns[0]}{last}") is not None:
            last += 1
        self.last = last - 1  # first - 1: a table without cells of its own, drawn by the column styles (중도탈락)
        self.style = {c: self._usual(c) for c in columns}
        self.like = max(self.last, first - 1)

    def _usual(self, column: str) -> str:
        """The style most rows of the column have: the first still look like the 예시 in places, the last has no lines."""
        own = Counter(s for n in range(self.first, self.last + 1) if (s := self._own(column, n)) is not None)
        if own:
            return own.most_common(1)[0][0]
        col = self.sheet.columns.get(_index(column))
        return "0" if col is None else col.get("style", "0")

    def _own(self, column: str, row: int) -> str | None:
        cell = self.sheet.cell(f"{column}{row}")
        return None if cell is None else cell.get("s", "0")

    def fill(self, rows: list[tuple]) -> None:
        end = self.first + len(rows) - 1
        for n in range(self.first, max(end, self.last) + 1):
            values = rows[n - self.first] if n <= end else (None,) * len(self.columns)
            for column, value in zip(self.columns, values, strict=True):
                ref = f"{column}{n}"
                if value is None and n <= self.last and self.sheet.cell(ref) is None:
                    continue
                cell = self.sheet.make(ref, self.style[column], self.like)
                if n <= end:
                    cell.set("s", self.style[column])
                self.sheet.put(cell, value)
                if isinstance(value, str) and _width(value) > float(self.sheet.columns[_index(column)].get("width", 9)):
                    cell.set("s", self.sheet.styles.at_left(cell.get("s")))
        self.sheet.grow(end)


def write(template: Path, form: FilledForm) -> bytes:
    with zipfile.ZipFile(template) as z:
        parts = [(info, z.read(info)) for info in z.infolist()]
    content = {info.filename: data for info, data in parts}
    book = _parse(content[WORKBOOK])
    part_of = _sheet_parts(book, _parse(content["xl/_rels/workbook.xml.rels"]))
    strings, styles = _Strings(_parse(content[STRINGS])), _Styles(style_root := _parse(content[STYLES]))
    sheets: dict[str, _Sheet] = {}

    def sheet(name: str) -> _Sheet:
        if name not in sheets:
            sheets[name] = _Sheet(_parse(content[part_of[name]]), strings, styles)
        return sheets[name]

    def put_all(cells: Cells) -> None:
        for (name, ref), value in cells.items():
            sheet(name).put(sheet(name).make(ref, "0", _split(ref)[1]), value)

    put_all(form.cells)
    put_all(form.results)
    for roster in form.rosters:
        _Table(sheet(roster.sheet), roster.first, roster.columns).fill(roster.rows)

    book.find(f"{N}calcPr").set("fullCalcOnLoad", "1")
    strings.close()
    edited = {WORKBOOK: book, STRINGS: strings.root, STYLES: style_root,
              **{part_of[name]: s.root for name, s in sheets.items()}}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as made:
        for info, data in parts:
            made.writestr(info, _bytes(edited[info.filename]) if info.filename in edited else data, zipfile.ZIP_DEFLATED)
    return out.getvalue()


@lru_cache(maxsize=32)
def room(template: Path, sheet: str, first: int, columns: str) -> int:
    """How many rows the form's own table has."""
    with zipfile.ZipFile(template) as z:
        part = _sheet_parts(_parse(z.read(WORKBOOK)), _parse(z.read("xl/_rels/workbook.xml.rels")))[sheet]
        found = _Sheet(_parse(z.read(part)), None, None)
    return _Table(found, first, columns).last - first + 1


def added_rows(template: Path, roster: Roster) -> int:
    """How many rows of the 명단 go below the form's own table; 0 for a table without an end of its own."""
    own = room(template, roster.sheet, roster.first, roster.columns)
    return max(0, len(roster.rows) - own) if own else 0
