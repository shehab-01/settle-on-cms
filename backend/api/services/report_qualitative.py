"""Writes the 정성 texts into the 신규인증 form (WO-33, 6): paragraphs, lists, bold, tables with merged cells, pictures.

The form has a paragraph ``${qualitative.1-1}`` where a 지표 is to be written, in the style of 재단's small headings.
The styles of the texts (글꼴, 크기: ``settings.yaml``) are added to the form's ``header.xml``, so another year's form
needs nothing but these paragraphs. The shape of a picture is the one 한글 itself saves.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from copy import deepcopy
from functools import cached_property

from lxml import etree
from lxml.builder import ElementMaker

from ieqas.qualitative import indicators
from ieqas.qualitative.doc import LISTS, UNPRINTABLE
from ieqas.qualitative.grid import Cell, grid
from ieqas.qualitative.images import PNG
from ieqas.qualitative.printed import NOTHING, blocks, headings, is_missing, same, text_of
from ieqas.reports.content import ReportData, settings

NS = {"hp": "http://www.hancom.co.kr/hwpml/2011/paragraph", "hc": "http://www.hancom.co.kr/hwpml/2011/core",
      "hh": "http://www.hancom.co.kr/hwpml/2011/head"}
P, C, H = (f"{{{NS[n]}}}" for n in ("hp", "hc", "hh"))
hp, hc = (ElementMaker(namespace=NS[n], nsmap=NS) for n in ("hp", "hc"))

PIXEL = 75  # HWPUNIT at 96 dpi, as 한글 takes it
PICTURE_HEIGHT = 50_000  # at most: about two thirds of a page
BULLETS = ("•", "-", "·")
NUMBERS = ("{}.", "{})", "({})")
CELL_MARGIN = 283  # 1 mm
TABLE_GAP = 850  # 3 mm, above and below
LONGEST = 60  # letters of a column that count for its width
LINE, HEAD_FILL, MISSING = "#0099CE", "#9EDAF4", "#C00000"  # the first two are the form's own tables
NUMBER = re.compile(r"[-~–+±()\d.,:%\s]*[\d%][-~–+±()\d.,:%\s]*(명|원|천원|개|건|회|점|학점|시간|년|월|일)?\s*")


def _text(p) -> str:
    return "".join("".join(t.itertext()) for t in p.iterfind(f"{P}run/{P}t"))


class _Styles:
    """Adds a style to header.xml the first time it is used, and gives its id."""

    def __init__(self, head) -> None:
        self.head = head
        self.words = settings()["qualitative"]
        self.known: dict[tuple, str] = {}

    def _add(self, kind: str, key: tuple, make) -> str:
        if (kind, *key) not in self.known:
            listed = self.head.find(f".//{H}{kind}")
            new = make(listed)
            new.set("id", str(max(int(e.get("id")) for e in listed) + 1))
            listed.append(new)
            listed.set("itemCnt", str(len(listed)))
            self.known[kind, *key] = new.get("id")
        return self.known[kind, *key]

    @cached_property
    def _font(self) -> dict[str, str]:
        name = self.words["font"]
        fonts = {f.get("lang").lower(): next((x.get("id") for x in f if x.get("face") == name), None)
                 for f in self.head.iter(f"{H}fontface")}
        if None in fonts.values():
            raise ValueError(f"the form has no font {name}")
        return fonts

    def char(self, size: int, bold: bool = False, color: str = "#000000") -> str:
        def make(listed):
            new = deepcopy(listed[0])
            new.set("height", str(size))
            new.set("textColor", color)
            for tag in ("bold", "italic"):
                for e in new.findall(H + tag):
                    new.remove(e)
            new.find(f"{H}fontRef").attrib.update(self._font)
            for tag, value in (("ratio", "100"), ("spacing", "0"), ("relSz", "100"), ("offset", "0")):
                e = new.find(H + tag)
                e.attrib.update(dict.fromkeys(e.attrib, value))
            if bold:
                new.find(f"{H}offset").addnext(etree.Element(f"{H}bold"))
            return new
        return self._add("charProperties", (size, bold, color), make)

    def para(self, align: str = "JUSTIFY", left: int = 0, hang: int = 0) -> str:
        """``hang``: the first line begins at ``left`` with its mark; the text, and the other lines, that much further."""
        def make(listed):
            new = deepcopy(listed[0])
            new.set("tabPrIDRef", self._hanging_tab if hang else "0")
            new.find(f"{H}align").set("horizontal", align)
            new.find(f"{H}heading").attrib.update({"type": "NONE", "idRef": "0", "level": "0"})
            for name in ("keepWithNext", "keepLines", "pageBreakBefore"):
                new.find(f"{H}breakSetting").set(name, "0")
            for margin in new.iter(f"{H}margin"):
                twice = 1 if margin.getparent().tag == f"{P}case" else 2  # 한글's older unit
                for e in margin:
                    e.set("value", str({"left": left, "intent": -hang}.get(etree.QName(e).localname, 0) * twice))
            for spacing in new.iter(f"{H}lineSpacing"):
                spacing.attrib.update({"type": "PERCENT", "value": str(self.words["line_spacing"])})
            return new
        return self._add("paraProperties", (align, left, hang), make)

    @cached_property
    def _hanging_tab(self) -> str:
        return self._add("tabProperties", (), lambda _: etree.Element(
            f"{H}tabPr", id="", autoTabLeft="1", autoTabRight="0"))

    def border(self, header: bool) -> str:
        def make(listed):
            new = etree.Element(f"{H}borderFill", id="", threeD="0", shadow="0", centerLine="NONE",
                                breakCellSeparateLine="0")
            for tag in ("slash", "backSlash"):
                etree.SubElement(new, H + tag, type="NONE", Crooked="0", isCounter="0")
            for side in ("left", "right", "top", "bottom"):
                etree.SubElement(new, f"{H}{side}Border", type="SOLID", width="0.12 mm", color=LINE)
            etree.SubElement(new, f"{H}diagonal", type="SOLID", width="0.1 mm", color="#000000")
            if header:
                etree.SubElement(etree.SubElement(new, f"{C}fillBrush"), f"{C}winBrush", faceColor=HEAD_FILL,
                                 hatchColor="#999999", alpha="0")
            return new
        return self._add("borderFills", (header,), make)


class Texts:
    """The texts of one report. ``pictures`` lists what the package has to get: (id, name, media type, content)."""

    def __init__(self, head, page, data: ReportData) -> None:
        self.styles, self.data = _Styles(head), data
        self.size, self.table_size = (settings()["qualitative"][k] for k in ("text_size", "table_size"))
        margin = page.find(f"{P}margin")
        self.width = int(page.get("width")) - int(margin.get("left")) - int(margin.get("right"))
        self.listed = {i["code"]: i for i in indicators(data.rules.school_type, data.year)}
        self.pictures: list[tuple[str, str, str, bytes]] = []
        self._ids = 1_900_000_000  # of tables and pictures, above those of the form
        self._drawn: dict[str, str] = {}

    def write(self, place, code: str) -> None:
        """In place of the paragraph ``place``."""
        written, titles = self.data.qualitative.get(code, NOTHING), headings(self.listed[code])
        missing = is_missing(written)
        tables = {same(title): (title, made) for title, made in written.tables.items()}

        def table_of(key: str) -> None:
            for block in tables.pop(key, ("", ()))[1]:
                for p in self._block(block):
                    place.addprevious(p)

        above = place.getprevious()
        printed = same(_text(above)) if above is not None else ""
        for block in blocks(written):
            if block["type"] == "paragraph" and (key := same(text_of(block))) in titles:
                if key != printed:  # the form has it already
                    place.addprevious(self._heading(place, titles[key]))
                table_of(key)
                continue
            for p in [self._missing(block)] if missing else self._block(block):
                place.addprevious(p)
        for key, (title, _) in list(tables.items()):  # those whose heading the staff did not write
            place.addprevious(self._heading(place, titles.get(key, f"  - {title}")))
            table_of(key)
        place.getparent().remove(place)

    @staticmethod
    def _heading(place, text: str):
        p = deepcopy(place)
        first, *others = p.iter(f"{P}t")
        first.text = text
        for t in others:
            t.getparent().remove(t)
        return p

    def _missing(self, block: dict):
        return self._paragraph([hp.run(hp.t(text_of(block)), charPrIDRef=self.styles.char(self.size, True, MISSING))])

    def _block(self, block: dict) -> Iterable:
        match block["type"]:
            case "table":
                if block.get("content"):
                    yield self._table(block)
            case "image":
                if block["attrs"]["id"] in self.data.pictures:
                    yield self._picture(block["attrs"]["id"])
            case _:
                yield from self._words(block, self.size)

    # ───────────── words ─────────────

    def _words(self, block: dict, size: int, align: str = "JUSTIFY", bold: bool = False) -> Iterable:
        if block["type"] in LISTS:
            yield from self._list(block, size, 0, 0, bold)
        else:
            yield self._paragraph(self._runs(block, size, bold), self.styles.para(align))

    def _list(self, block: dict, size: int, left: int, level: int, bold: bool) -> Iterable:
        ordered = block["type"] == "orderedList"
        items, marks = block.get("content", []), (NUMBERS if ordered else BULLETS)
        mark = marks[min(level, len(marks) - 1)]
        longest = len(mark.format(len(items)))
        hang = size * (longest + 1) // 2  # a digit is half as wide as a letter
        for n, item in enumerate(items, 1):
            first, *others = item["content"]
            yield self._paragraph(self._runs(first, size, bold, mark.format(n)),
                                  self.styles.para(left=left, hang=hang))
            for b in others:
                if b["type"] in LISTS:
                    yield from self._list(b, size, left + hang, level + 1, bold)
                else:
                    yield self._paragraph(self._runs(b, size, bold), self.styles.para(left=left + hang))

    def _runs(self, paragraph: dict, size: int, bold: bool = False, mark: str = "") -> list:
        runs: list = []

        def words(of_bold: bool):
            style = self.styles.char(size, of_bold)
            if not runs or runs[-1].get("charPrIDRef") != style:
                runs.append(hp.run(hp.t(), charPrIDRef=style))
            return runs[-1][-1]

        def add(t, text: str) -> None:
            if len(t):
                t[-1].tail = (t[-1].tail or "") + text
            else:
                t.text = (t.text or "") + text

        if mark:
            t = words(bold)
            add(t, mark)
            t.append(hp.tab(width="0", leader="0", type="1"))
        for c in paragraph.get("content", ()):
            t = words(bold or "marks" in c)
            if c["type"] == "hardBreak":
                t.append(hp.lineBreak())
            else:
                add(t, UNPRINTABLE.sub("", re.sub(r"[\t\n]", " ", c["text"])))
        return runs or [hp.run(charPrIDRef=self.styles.char(size))]

    def _paragraph(self, runs: list, para: str | None = None):
        return hp.p(*runs, id="0", paraPrIDRef=para or self.styles.para(), styleIDRef="0", pageBreak="0",
                    columnBreak="0", merged="0")

    # ───────────── tables ─────────────

    def _widths(self, cells: list[Cell], columns: int) -> list[int]:
        """The width of the page: a column gets what its longest line needs, and those that need more than there is
        share what the others leave."""
        need = [2] * columns
        for c in cells:
            if c.cols == 1:
                longest = max((sum(1 + (ch > "\u2000") for ch in text_of(b)) for b in c.content), default=0)
                need[c.col] = max(need[c.col], min(longest, 2 * LONGEST))
        wide = [n * self.table_size // 2 + 3 * CELL_MARGIN for n in need]
        if sum(wide) <= self.width:
            widths = [self.width * n // sum(wide) for n in wide]
        else:
            widths, left = [0] * columns, self.width
            for done, i in enumerate(sorted(range(columns), key=wide.__getitem__)):
                widths[i] = min(wide[i], left // (columns - done))
                left -= widths[i]
        widths[-1] += self.width - sum(widths)
        return widths

    def _table(self, table: dict):
        """Not 글자처럼 취급, so that a long one goes on over the next pages, with its head row again."""
        g = grid(table)
        widths = self._widths(g.cells, g.cols)
        margin = str(min(CELL_MARGIN, min(widths) // 10))
        line = self.table_size * self.styles.words["line_spacing"] // 100 + 2 * CELL_MARGIN
        head_row = all(c.header for c in g.cells if c.row == 0)
        rows = [hp.tr() for _ in range(g.rows)]
        for c in g.cells:
            align = "CENTER" if c.header or NUMBER.fullmatch("".join(map(text_of, c.content))) else "LEFT"
            words = [p for b in c.content for p in self._words(b, self.table_size, align, c.header)]
            rows[c.row].append(hp.tc(
                hp.subList(*words, id="", textDirection="HORIZONTAL", lineWrap="BREAK", vertAlign="CENTER",
                           linkListIDRef="0", linkListNextIDRef="0", textWidth="0", textHeight="0", hasTextRef="0",
                           hasNumRef="0"),
                hp.cellAddr(colAddr=str(c.col), rowAddr=str(c.row)),
                hp.cellSpan(colSpan=str(c.cols), rowSpan=str(c.rows)),
                hp.cellSz(width=str(sum(widths[c.col:c.col + c.cols])), height=str(line * c.rows)),
                hp.cellMargin(left=margin, right=margin, top=str(CELL_MARGIN), bottom=str(CELL_MARGIN)),
                name="", header=str(int(head_row and c.row == 0)), hasMargin="1", protect="0", editable="0", dirty="0",
                borderFillIDRef=self.styles.border(c.header)))
        return self._paragraph([hp.run(hp.tbl(
            *self._place(self.width, line * g.rows, as_char="0", gap=TABLE_GAP),
            hp.inMargin(left=margin, right=margin, top=str(CELL_MARGIN), bottom=str(CELL_MARGIN)), *rows,
            **self._object("TABLE"), pageBreak="CELL", repeatHeader="1", rowCnt=str(g.rows), colCnt=str(g.cols),
            cellSpacing="0", borderFillIDRef=self.styles.border(False), noAdjust="0"),
            charPrIDRef=self.styles.char(self.table_size))])

    def _object(self, kind: str) -> dict[str, str]:
        self._ids += 1
        return {"id": str(self._ids), "zOrder": str(self._ids - 1_900_000_000 + 1000), "numberingType": kind,
                "textWrap": "TOP_AND_BOTTOM", "textFlow": "BOTH_SIDES", "lock": "0", "dropcapstyle": "None"}

    @staticmethod
    def _place(width: int, height: int, as_char: str, gap: int = 0) -> tuple:
        return (hp.sz(width=str(width), widthRelTo="ABSOLUTE", height=str(height), heightRelTo="ABSOLUTE", protect="0"),
                hp.pos(treatAsChar=as_char, affectLSpacing="0", flowWithText="1", allowOverlap="0", holdAnchorAndSO="0",
                       vertRelTo="PARA", horzRelTo="COLUMN", vertAlign="TOP", horzAlign="LEFT", vertOffset="0",
                       horzOffset="0"),
                hp.outMargin(left="0", right="0", top=str(gap), bottom=str(gap)))

    # ───────────── pictures ─────────────

    def _picture(self, image_id: str):
        picture = self.data.pictures[image_id]
        if image_id not in self._drawn:
            name = f"qualitative{len(self.pictures) + 1}"
            ext, media = ("png", "image/png") if picture.content_type == PNG else ("jpg", "image/jpg")
            self.pictures.append((name, f"BinData/{name}.{ext}", media, picture.content))
            self._drawn[image_id] = name
        full = picture.width * PIXEL, picture.height * PIXEL
        share = min(1, self.width / full[0], PICTURE_HEIGHT / full[1])
        w, h = (max(1, int(side * share)) for side in full)
        same_size = {f"e{i}": "1" if i in (1, 5) else "0" for i in range(1, 7)}
        corners = ((0, 0), (w, 0), (w, h), (0, h))
        drawn = hp.pic(
            hp.offset(x="0", y="0"), hp.orgSz(width=str(w), height=str(h)), hp.curSz(width="0", height="0"),
            hp.flip(horizontal="0", vertical="0"),
            hp.rotationInfo(angle="0", centerX=str(w // 2), centerY=str(h // 2), rotateimage="1"),
            hp.renderingInfo(*(hc(tag, **same_size) for tag in ("transMatrix", "scaMatrix", "rotMatrix"))),
            hc.img(binaryItemIDRef=self._drawn[image_id], bright="0", contrast="0", effect="REAL_PIC", alpha="0"),
            hp.imgRect(*(hc(f"pt{i}", x=str(x), y=str(y)) for i, (x, y) in enumerate(corners))),
            hp.imgClip(left="0", right=str(full[0]), top="0", bottom=str(full[1])),
            hp.inMargin(left="0", right="0", top="0", bottom="0"),
            hp.imgDim(dimwidth=str(full[0]), dimheight=str(full[1])), hp.effects(), *self._place(w, h, as_char="1"),
            **self._object("PICTURE"), href="", groupLevel="0", instid=str(self._ids - 1_000_000_000), reverse="0")
        return self._paragraph([hp.run(drawn, hp.t(), charPrIDRef=self.styles.char(self.size))], self.styles.para("CENTER"))
