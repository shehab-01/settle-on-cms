"""Reading a made 정량지표 보고서 (.hwpx), and the CEO's Word samples it is compared with (tests/fixtures/reports)."""

from __future__ import annotations

import re
import zipfile
from io import BytesIO
from pathlib import Path

from lxml import etree

from api.services import report_hwpx
from api.services.report_hwpx import P, _text
from ieqas.reports.content import FORMS, TOKEN, Report, ReportData
from tests.ieqas_sample import sample_ctx

SAMPLES = Path(__file__).parent / "fixtures" / "reports"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SECTION = "Contents/section0.xml"


def report(track="monitoring", outcomes=None, rules=None, **kwargs) -> ReportData:
    return ReportData(**{"track": track, "year": 2026, "school": "○○대학교", "campus": "main",
                         "rules": rules or sample_ctx(track).rules, "outcomes": outcomes or {}, **kwargs})


def package(data: ReportData) -> zipfile.ZipFile:
    return zipfile.ZipFile(BytesIO(report_hwpx.write(Report(data), "보고서")))


def section(data: ReportData) -> etree._Element:
    return etree.fromstring(package(data).read(SECTION))


def form_names(track: str) -> list[str]:
    """The ``${names}`` in the track's form, in its order."""
    form = etree.fromstring(zipfile.ZipFile(FORMS / f"{track}.hwpx").read(SECTION))
    return [n for p in form.iter(f"{P}p") for n in TOKEN.findall(_text(p))]


def lines(root) -> list[str]:
    """The paragraphs outside the tables that have a text."""
    return [t for p in root.findall(f"{P}p") if (t := _text(p).strip())]


def cells(table) -> dict[tuple[int, int], str]:
    out = {}
    for tr in table.findall(f"{P}tr"):
        for tc in tr.findall(f"{P}tc"):
            at = tc.find(f"{P}cellAddr")
            out[int(at.get("rowAddr")), int(at.get("colAddr"))] = "\n".join(
                _text(p) for p in tc.iterfind(f"{P}subList/{P}p"))
    return out


def tables(root) -> list[dict[tuple[int, int], str]]:
    return [cells(t) for t in root.iter(f"{P}tbl")]


def texts(data: ReportData) -> str:
    """Every paragraph, in tables too."""
    return "\n".join(_text(p) for p in section(data).iter(f"{P}p"))


def plain(text: str) -> str:
    return re.sub(r"\s", "", text)


def sample(track: str) -> tuple[list[str], list[list[str]]]:
    """(the lines, the texts of each table) of the CEO's sample, from its cover on; without spaces."""
    def text(e) -> str:
        return plain("".join(t.text or "" for t in e.iter(W + "t")))

    root = etree.fromstring(zipfile.ZipFile(SAMPLES / f"{track}_sample.docx").read("word/document.xml"))
    body = root.find(W + "body")
    return ([t for p in body.findall(W + "p") if (t := text(p))],
            [[t for c in table.iter(W + "tc") if (t := text(c))] for table in body.findall(W + "tbl")])
