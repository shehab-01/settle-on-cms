"""Fills 재단's form (``ieqas/reports/{track}.hwpx``) with a report's values.

A .hwpx is a zip of XML. The text of the document is in ``Contents/section0.xml``; only its ``${names}`` are replaced, so
fonts, lines and the pages the school fills in itself (신청서, 체크리스트) stay as 재단 made them.

The file also keeps where every line ends (``linesegarray``). 한글 works that out again where it is missing, so it is taken
out where a value changes the text, and left elsewhere: without KoPub on the PC, 재단's narrow table heads would wrap.
"""

from __future__ import annotations

import re
import zipfile
from collections.abc import Callable
from copy import deepcopy
from datetime import datetime, timezone
from io import BytesIO

from lxml import etree

from ieqas.reports.content import FORMS, TOKEN, Report, replace_tokens, settings

P = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
OPF = "{http://www.idpf.org/2007/opf/}"
SECTION, ABOUT, PREVIEW = "Contents/section0.xml", "Contents/content.hpf", "Preview/PrvText.txt"
# what XML 1.0 cannot hold, e.g. a control character pasted into a memo
UNWRITABLE = re.compile("[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def _text(p) -> str:
    return "".join("".join(t.itertext()) for t in p.iterfind(f"{P}run/{P}t"))


def _lay_out_again(p) -> None:
    """The paragraph, and those of the cells and tables it is in, which may grow with it."""
    for around in [p, *p.iterancestors(f"{P}p")]:
        for lines in around.findall(f"{P}linesegarray"):
            around.remove(lines)


def _one_line_text(p, names: list[str]) -> bool:
    """A one-line text with a criterion, a 산식 or the year in it: about as long as it was, so its line can stay."""
    lines = p.find(f"{P}linesegarray")
    return lines is not None and len(lines) == 1 and all(
        n in settings()["rules"] or n.startswith("formula.") or n in ("year", "last_year") for n in names)


def _fill(p, value_of: Callable[[str], str]) -> None:
    """Replace the names in one paragraph. A value of several lines becomes as many paragraphs, and a paragraph that is
    only a 소명 내용 goes when there is none."""
    text = _text(p)
    names = TOKEN.findall(text)
    pieces = [s for t in p.iterfind(f"{P}run/{P}t") for s in (t.text, *(e.tail for e in t)) if s]
    if names != [n for s in pieces for n in TOKEN.findall(s)] or text.count("${") != len(names):
        raise ValueError(f"a name in the form is not in one piece: {text}")
    if not names:
        return
    if not _one_line_text(p, names):
        _lay_out_again(p)

    def replaced(s: str) -> str:
        return UNWRITABLE.sub("", replace_tokens(s, value_of))

    filled = replaced(text)
    if names[0].startswith("claims.") and not filled.strip():
        p.getparent().remove(p)
        return
    lines = filled.split("\n")
    for line in reversed(lines[1:]):
        more = deepcopy(p)
        _write(more, line)
        p.addnext(more)
    if len(lines) > 1:
        _write(p, lines[0])
        return
    for t in p.iterfind(f"{P}run/{P}t"):  # the runs keep their own styles
        t.text = t.text and replaced(t.text)
        for e in t:
            e.tail = e.tail and replaced(e.tail)


def _write(p, text: str) -> None:
    """The whole paragraph in the style of its first text."""
    first, *others = p.findall(f"{P}run/{P}t")
    for t in others:
        t.getparent().remove(t)
    for e in list(first):
        first.remove(e)
    first.text = text


def _program_rows(table, report: Report) -> dict:
    """The 법령교육 table gets a row per program, at least the form's own; returns the values of each paragraph in it."""
    rows = table.findall(f"{P}tr")
    kept = [i for i, tr in enumerate(rows) if any("${program." in _text(p) for p in tr.iter(f"{P}p"))]
    programs = report.programs(at_least=len(kept))
    last, extra = kept[-1], len(programs) - len(kept)
    for i, tr in enumerate(rows[:last]):
        for tc in tr.findall(f"{P}tc"):  # the cells that go down over the programs
            span = tc.find(f"{P}cellSpan")
            if i + int(span.get("rowSpan")) > last:
                span.set("rowSpan", str(int(span.get("rowSpan")) + extra))
    for _ in range(extra):
        rows[last].addnext(deepcopy(rows[last]))
    rows = table.findall(f"{P}tr")
    table.set("rowCnt", str(len(rows)))
    found = {}
    for i, tr in enumerate(rows):
        for address in tr.iterfind(f"{P}tc/{P}cellAddr"):
            address.set("rowAddr", str(i))
        values = programs[min(max(i - kept[0], 0), len(programs) - 1)]
        found.update((p, values) for p in tr.iter(f"{P}p"))
    return found


def _body_only(root) -> None:
    """Without 표지·목차: the document begins on the page where the page number starts again."""
    pages = root.findall(f"{P}p")
    begin = next(i for i, p in enumerate(pages) if p.find(f"{P}run/{P}ctrl/{P}newNum") is not None)
    runs, body = pages[0].findall(f"{P}run"), pages[begin]
    for run in runs:  # the page, the page number and the header of the document
        for e in list(run):
            if e.tag != f"{P}secPr" and (e.tag != f"{P}ctrl" or e.find(f"{P}pageHiding") is not None):
                run.remove(e)
    for p in pages[:begin]:
        root.remove(p)
    body[:0] = [run for run in runs if len(run)]
    body.set("pageBreak", "0")


def _section(xml: bytes, report: Report) -> bytes:
    root = etree.fromstring(xml)
    if not report.data.cover:
        _body_only(root)
    if not report.data.draft:
        for header in list(root.iter(f"{P}header")):
            if "${draft}" in "".join(header.itertext()):
                header.getparent().getparent().remove(header.getparent())
    of_program = {}
    for table in list(root.iter(f"{P}tbl")):
        if any("${program." in _text(p) for p in table.iterfind(f"{P}tr/{P}tc/{P}subList/{P}p")):
            of_program.update(_program_rows(table, report))
    for p in list(root.iter(f"{P}p")):  # each once: what a school typed may look like a name too
        values = of_program.get(p, {})
        _fill(p, lambda name: values[name] if name in values else report.field(name))
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _about(xml: bytes, title: str) -> bytes:
    root = etree.fromstring(xml)
    root.find(f"{OPF}metadata/{OPF}title").text = title
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    known = {"creator": "SettleOn", "lastsaveby": "SettleOn", "CreatedDate": now, "ModifiedDate": now, "date": now}
    for meta in root.iterfind(f"{OPF}metadata/{OPF}meta"):
        if meta.get("name") in known:
            meta.text = known[meta.get("name")]
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def write(report: Report, title: str) -> bytes:
    changed = {SECTION: lambda xml: _section(xml, report), ABOUT: lambda xml: _about(xml, title),
               PREVIEW: lambda _: title.encode()}
    out = BytesIO()
    with (zipfile.ZipFile(FORMS / f"{report.data.track}.hwpx") as form, zipfile.ZipFile(out, "w") as made):
        for item in form.infolist():  # in the form's order: mimetype comes first, uncompressed
            content = form.read(item)
            if item.filename in changed:
                content = changed[item.filename](content)
            made.writestr(item, content, compress_type=item.compress_type)
    return out.getvalue()
