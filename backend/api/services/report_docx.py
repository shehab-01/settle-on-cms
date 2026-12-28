"""Writes a built report (``ieqas.reports.content.build``) as .docx (WO-22).

python-docx makes the package; paragraphs and tables are written as XML, because 장평 (w:w), 자간 (w:spacing), exact
line heights and the lines of each cell have no python-docx call. 한글 starts a new page only at ``pageBreakBefore``,
not at a section, so the template carries both.
"""

from __future__ import annotations

import re
from copy import deepcopy
from datetime import datetime, timezone
from io import BytesIO

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

PAGE = "${page}"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"
# what XML 1.0 cannot hold, e.g. a control character pasted into a memo
UNWRITABLE = re.compile("[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def _el(tag: str, *children, **attributes):
    e = OxmlElement(f"w:{tag}")
    for k, v in attributes.items():
        if v is not None:
            e.set(qn(f"w:{k}"), str(v))
    e.extend(c for c in children if c is not None)
    return e


def _font(f: dict):
    name = f["name"]
    return _el(
        "rPr", _el("rFonts", ascii=name, hAnsi=name, eastAsia=name, cs=name),
        _el("b") if f.get("bold") else None,
        _el("color", val=f["color"]) if "color" in f else None,
        _el("spacing", val=f["tracking"]) if "tracking" in f else None,
        _el("w", val=f["scale"]) if "scale" in f else None,
        _el("sz", val=f["size"]), _el("szCs", val=f["size"]),
    )


def _run(font: dict, *children):
    return _el("r", _font(font), *children)


def _text(text: str) -> list:
    """Text with its tabs and line breaks."""
    out = []
    for part in re.split(r"([\t\n])", UNWRITABLE.sub("", text)):
        if part in ("\t", "\n"):
            out.append(_el("tab" if part == "\t" else "br"))
        elif part:
            t = _el("t")
            t.text = part
            t.set(SPACE, "preserve")
            out.append(t)
    return out


def _page_field(font: dict) -> list:
    instruction = _el("instrText")
    instruction.text = " PAGE "
    instruction.set(SPACE, "preserve")
    return [_run(font, _el("fldChar", fldCharType="begin")), _run(font, instruction),
            _run(font, _el("fldChar", fldCharType="separate")), _run(font, *_text("1")),
            _run(font, _el("fldChar", fldCharType="end"))]


def _paragraph(p: dict, section=None):
    properties = _el(
        "pPr",
        _el("keepNext") if p.get("keep_next") else None,
        _el("pageBreakBefore") if p.get("page_break") else None,
        _el("tabs", _el("tab", val="right", leader="dot", pos=p["tab"])) if p.get("tab") else None,
        _el("spacing", before=p.get("before", 0), after=p.get("after", 0), line=p.get("line"),
            lineRule="exact" if p.get("line") else None),
        _el("ind", left=p.get("left"), right=p.get("right"), hanging=p.get("hanging"), firstLine=p.get("firstLine"))
        if any(k in p for k in ("left", "right", "hanging", "firstLine")) else None,
        _el("jc", val=p["align"]) if p.get("align") else None,
        _font(p["font"]), section,
    )
    e = _el("p", properties)
    for i, part in enumerate(p["text"].split(PAGE)):
        if i:
            e.extend(_page_field(p["font"]))
        if part:
            text, tab, _ = part.partition("\t") if p.get("tab") else (part, "", "")
            e.append(_run(p["font"], *_text(text)))
            if tab:  # the dots of 목차 are not narrowed
                e.append(_run({k: v for k, v in p["font"].items() if k not in ("scale", "tracking")}, _el("tab")))
    return e


def _sides(tag: str, values: dict, attributes):
    return _el(tag, *(_el(side, **attributes(v)) for side, v in values.items())) if values else None


def _table(t: dict):
    rows = []
    for r in t["rows"]:
        cells, at = [], 0
        for c in r["cells"]:
            width = sum(t["grid"][at:at + c["span"]])
            at += c["span"]
            cells.append(_el(
                "tc",
                _el("tcPr", _el("tcW", w=width, type="dxa"),
                    _el("gridSpan", val=c["span"]) if c["span"] > 1 else None,
                    _el("vMerge", val={"start": "restart", "down": "continue"}[c["merge"]]) if c["merge"] else None,
                    _sides("tcBorders", c["lines"], lambda v: {"val": v[0], "sz": v[2], "space": 0, "color": v[1]}),
                    _el("shd", val="clear", color="auto", fill=c["fill"]) if c["fill"] else None,
                    _sides("tcMar", c["margins"], lambda v: {"w": v, "type": "dxa"}),
                    _el("vAlign", val=c["valign"]) if c["valign"] else None),
                *(_paragraph(p) for p in c["paras"])))
        if at != len(t["grid"]):
            raise ValueError(f"a row of {at} columns in a table of {len(t['grid'])}")
        rows.append(_el("tr", _el("trPr", _el("cantSplit"), _el("trHeight", val=r["height"], hRule="atLeast")), *cells))
    return _el(
        "tbl",
        _el("tblPr", _el("tblW", w=sum(t["grid"]), type="dxa"), _el("jc", val=t["align"]) if t["align"] else None,
            _el("tblLayout", type="fixed")),
        _el("tblGrid", *(_el("gridCol", w=w) for w in t["grid"])), *rows)


def _defaults(doc, font: dict) -> None:
    """The document's own font instead of the package's theme font, and no spacing it brings along."""
    styles = doc.styles.element
    run = styles.find(f"{qn('w:docDefaults')}/{qn('w:rPrDefault')}")
    run.clear()
    run.append(_font(font))
    paragraph = styles.find(f"{qn('w:docDefaults')}/{qn('w:pPrDefault')}")
    if paragraph is not None:
        paragraph.clear()
    compat = doc.settings.element.find(qn("w:compat"))  # as the sample: tables begin at the margin (Word 2013 on)
    for old in list(compat):
        compat.remove(old)
    compat.append(_el("compatSetting", name="compatibilityMode", uri="http://schemas.microsoft.com/office/word", val=15))
    for style in styles.findall(qn("w:style")):  # the package's table margins would move every table to the left
        if style.get(qn("w:type")) == "table" and (table := style.find(qn("w:tblPr"))) is not None:
            style.remove(table)
    normal = doc.styles["Normal"].element
    for tag in ("w:rPr", "w:pPr"):
        if (found := normal.find(qn(tag))) is not None:
            normal.remove(found)


def write(report: dict, title: str) -> bytes:
    doc = Document()
    _defaults(doc, report["default"])
    last = doc.sections[0]
    page = report["page"]
    size = _el("pgSz", w=page["width"], h=page["height"])
    margins = _el("pgMar", **{k: page[k] for k in ("top", "right", "bottom", "left", "header", "footer", "gutter")})

    def put(part, p: dict) -> None:
        part.is_linked_to_previous = False
        for old in list(part._element):
            part._element.remove(old)
        part._element.append(_paragraph(p))

    if report["header"]:
        put(last.header, report["header"])
    put(last.footer, report["page_number"])
    references = {"header": last._sectPr.find(qn("w:headerReference")), "footer": last._sectPr.find(qn("w:footerReference"))}

    def section(numbered: bool, first: bool):
        """``first``: a section that only begins the document has no break to name."""
        return _el(
            "sectPr", deepcopy(references["header"]), deepcopy(references["footer"]) if numbered else None,
            None if first else _el("type", val="nextPage"), deepcopy(size), deepcopy(margins),
            _el("pgNumType", start=report["page_number"]["start"]) if numbered else None)

    body = doc.element.body
    for old in list(body):
        body.remove(old)
    parts = report["sections"]
    blank = {"kind": "p", "text": "", "font": report["default"], "line": 20}
    for i, part in enumerate(parts):
        for b in part["blocks"]:
            body.append(_table(b) if b["kind"] == "t" else _paragraph(b))
        properties = section(part["numbered"], first=i == 0)
        body.append(properties if i == len(parts) - 1 else _paragraph(blank, properties))

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    about = doc.core_properties
    about.title, about.author, about.last_modified_by, about.comments = title[:255], "SettleOn", "SettleOn", ""
    about.created = about.modified = now
    out = BytesIO()
    doc.save(out)
    return out.getvalue()
