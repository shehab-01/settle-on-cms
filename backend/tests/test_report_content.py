"""정량지표 보고서 (work order v1.1, WO-22~28; ieqas/reports, api/services/report_docx.py): the files look like the CEO's
Word samples (tests/fixtures/reports), and say what the indicators and the rules say. No database.
"""

from __future__ import annotations

import dataclasses
import re
import zipfile
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from lxml import etree

from api.services.report_docx import write
from ieqas.calc.dropout import DropoutClaimIn, DropoutDisclosureIn
from ieqas.calc.law_edu import LawAttendanceIn, LawProgramIn
from ieqas.calc.types import IndicatorValue
from ieqas.domain import Indicator, ResultStatus
from ieqas.pipeline import calculate
from ieqas.reports import template
from ieqas.reports.content import (
    ROSTER_NOTE,
    TRACKS,
    ReportData,
    build,
    claim_sentence,
    file_name,
    formula_text,
    rule_text,
    shown_values,
)
from ieqas.rules.loader import load_seed_cell_map, seed_ruleset, seed_years
from tests.ieqas_sample import sample_ctx, sample_data

SAMPLES = Path(__file__).parent / "fixtures" / "reports"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def report(track="monitoring", outcomes=None, rules=None, **kwargs) -> ReportData:
    return ReportData(**{"track": track, "year": 2026, "school": "○○대학교", "campus": "main",
                         "rules": rules or sample_ctx(track).rules, "outcomes": outcomes or {}, **kwargs})


def document(data: ReportData) -> dict[str, etree._Element]:
    package = zipfile.ZipFile(BytesIO(write(build(data), "보고서")))
    return {n: etree.fromstring(package.read(n)) for n in package.namelist() if n.endswith(".xml")}


# ───────────── reading a .docx ─────────────


def _attributes(e) -> dict:
    return {k.removeprefix(W): v for k, v in e.attrib.items()} if e is not None else {}


def _val(e, tag: str) -> str | None:
    found = None if e is None else e.find(W + tag)
    return None if found is None else found.get(W + "val")


def _font(r) -> tuple:
    fonts = _attributes(None if r is None else r.find(W + "rFonts"))
    bold = r is not None and r.find(W + "b") is not None
    return fonts.get("eastAsia"), _val(r, "sz"), _val(r, "color"), _val(r, "w"), _val(r, "spacing"), bold


def _text(p) -> str:
    out = ""
    for e in p.iter(W + "t", W + "br", W + "tab"):
        if e.getparent().tag != W + "tabs":
            out += (e.text or "") if e.tag == W + "t" else "\n" if e.tag == W + "br" else "\t"
    return out


def _paragraph(p) -> dict:
    pr = p.find(W + "pPr")
    space = _attributes(None if pr is None else pr.find(W + "spacing"))
    indent = _attributes(None if pr is None else pr.find(W + "ind"))
    text = _text(p)
    runs = [r for r in p.findall(W + "r") if _text(r).strip()]
    return {
        "text": text.strip("\u3000"), "align": _val(pr, "jc"), "line": space.get("line"), "rule": space.get("lineRule"),
        "before": int(space.get("before", 0)), "after": int(space.get("after", 0)),
        "indent": {k: v for k, v in indent.items() if v != "0"},
        "page_break": pr is not None and pr.find(W + "pageBreakBefore") is not None,
        "dots": [_attributes(t) for t in pr.iter(W + "tab")] if pr is not None else [],
        "font": _font(runs[0].find(W + "rPr")) if runs else None,
    }


def _table(t) -> dict:
    rows = []
    for tr in t.findall(W + "tr"):
        cells = []
        for tc in tr.findall(W + "tc"):
            pr = tc.find(W + "tcPr")
            merge = pr.find(W + "vMerge")
            lines, margins, fill = (pr.find(W + tag) for tag in ("tcBorders", "tcMar", "shd"))
            cells.append({
                "span": _val(pr, "gridSpan") or "1",
                "merge": None if merge is None else merge.get(W + "val") or "continue",
                "fill": (fill.get(W + "fill") or "").upper() if fill is not None else None,
                "lines": {e.tag.removeprefix(W): (e.get(W + "val"), e.get(W + "color").upper(), e.get(W + "sz"))
                          for e in lines} if lines is not None else {},
                "margins": {e.tag.removeprefix(W): e.get(W + "w") for e in margins} if margins is not None else {},
                "valign": _val(pr, "vAlign"), "paragraphs": [_paragraph(p) for p in tc.findall(W + "p")],
            })
        rows.append({"height": _val(tr.find(W + "trPr"), "trHeight"),
                     "whole": tr.find(f"{W}trPr/{W}cantSplit") is not None, "cells": cells})
    return {"align": _val(t.find(W + "tblPr"), "jc"), "grid": [int(c.get(W + "w")) for c in t.find(W + "tblGrid")],
            "rows": rows}


def blocks(root) -> list[dict]:
    """Paragraphs and tables; the empty ones that only end a section are left out."""
    return [_table(e) if e.tag == W + "tbl" else _paragraph(e) for e in root.find(W + "body")
            if e.tag != W + "sectPr" and e.find(f"{W}pPr/{W}sectPr") is None]


def sample(track: str):
    return etree.fromstring(zipfile.ZipFile(SAMPLES / f"{track}_sample.docx").read("word/document.xml"))


def cell_text(cell: dict) -> str:
    return "\n".join(p["text"] for p in cell["paragraphs"])


# ───────────── the look (R-01 ~ R-05) ─────────────

# What is meant to differ from the samples: {track: {block: cells or None}}; anything else is a mistake.
COVER = {1: {(0, 1), (0, 3)}}  # only the chosen 학교구분 and 본교/분교
MEANT = {
    # 목차 and the first heading start their page by themselves (한글); the 심사기준 the sample left empty; 법령교육 table: a
    # row per program and one 소계
    "monitoring": {**COVER, 14: "page_break", 30: "page_break", 60: "rows", 67: {(2, 4), (3, 4)}},
    # the letters A~E are written like the numbers beside them
    "survey": {**COVER, 59: {(1, 3), (1, 4), (1, 5), (2, 4), (3, 3)}},
}


@pytest.mark.parametrize("track", TRACKS)
def test_an_empty_report_is_the_sample(track) -> None:
    made, wanted = blocks(document(report(track))["word/document.xml"]), blocks(sample(track))
    assert len(made) == len(wanted)
    different = {}
    for i, (a, b) in enumerate(zip(made, wanted, strict=True)):
        if "rows" not in b:
            if a != b:
                different[i] = {k for k in a if a[k] != b[k]}
            continue
        assert (a["grid"], a["align"]) == (b["grid"], b["align"]), i  # R-03: the same widths
        if len(a["rows"]) != len(b["rows"]):
            different[i] = "rows"
            continue
        for n, (x, y) in enumerate(zip(a["rows"], b["rows"], strict=True)):
            assert (x["height"], x["whole"]) == (y["height"], True), (i, n)  # R-04: no row is split over two pages
            for m, (c, d) in enumerate(zip(x["cells"], y["cells"], strict=True)):
                value = not cell_text(d)  # empty in the sample: how its number will look is ours to say
                same = {k for k in c if k not in ("paragraphs", "margins" if value else "")}
                if {k: c[k] for k in same} != {k: d[k] for k in same} or (not value and c != d) or (
                        value and cell_text(c)):
                    different.setdefault(i, set()).add((n, m))
    page_break = {i: v for i, v in different.items() if v == {"page_break"}}
    assert {**different, **dict.fromkeys(page_break, "page_break")} == MEANT[track]


@pytest.mark.parametrize("track", TRACKS)
def test_the_page_is_the_samples(track) -> None:
    parts = document(report(track))
    made, wanted = ([{t: _attributes(s.find(W + t)) for t in ("pgSz", "pgMar", "pgNumType")}
                     for s in root.iter(W + "sectPr")] for root in (parts["word/document.xml"], sample(track)))
    for s in wanted:
        s["pgSz"].pop("orient")
    assert made == wanted and len(made) == 3
    assert made[0]["pgMar"] == {"top": "1814", "bottom": "1701", "left": "1304", "right": "1304", "header": "907",
                                "footer": "850", "gutter": "0"}
    numbered = [s.find(W + "footerReference") is not None for s in parts["word/document.xml"].iter(W + "sectPr")]
    assert numbered == [False, False, True]
    [footer] = [root for name, root in parts.items() if "footer" in name]
    assert re.sub(r"\s", "", "".join(footer.itertext())) == "-PAGE1-"
    assert not [name for name in parts if "header" in name]  # nothing over a report for submission


def test_without_cover_only_the_body_is_made() -> None:
    for track in TRACKS:
        root = document(report(track, cover=False))["word/document.xml"]
        found, whole = blocks(root), blocks(document(report(track))["word/document.xml"])
        assert len(list(root.iter(W + "sectPr"))) == 1 and not found[0]["page_break"]
        assert found[1:] == whole[-len(found) + 1:]


def test_every_page_of_a_draft_says_so() -> None:
    data = report(draft=True)
    parts = document(data)
    [header] = [root for name, root in parts.items() if "header" in name]
    assert "".join(header.itertext()) == "초안 · 확인용 — 제출용 값이 아닙니다"
    assert all(s.find(W + "headerReference") is not None for s in parts["word/document.xml"].iter(W + "sectPr"))
    assert file_name(data) == "대학교_2026_모니터링_정량지표_보고서_초안.docx"


def test_the_file_name_has_safe_characters_only() -> None:
    assert file_name(report("survey", school='한국(서울)/"A"  대학교')) == "한국 서울 A 대학교_2026_실태조사_정량지표_보고서.docx"
    assert file_name(report(school="??")).startswith("대학_2026_")
    assert len(file_name(report(school="가" * 200))) < 120


@pytest.mark.parametrize("track", TRACKS)
def test_the_contents_name_the_indicators_of_the_track(track) -> None:
    spec = template.load(track)
    listed = [b["text"].strip() for b in spec["toc"] if re.match(r"\d\.", b.get("text", ""))]
    headings = [b["text"] for b in spec["body"] if b.get("style") == "heading"]
    assert [x[:2] for x in listed] == [x[:2] for x in headings] and len(listed) == {"monitoring": 4, "survey": 5}[track]


def test_a_text_word_cannot_hold_does_not_break_the_file() -> None:
    root = document(report("survey", inputs={"video30_rule": "별첨\x0b 1\n학칙 <제3조> & 세칙\ud800"}))["word/document.xml"]
    texts = [cell_text(c) for b in blocks(root) if "rows" in b for r in b["rows"] for c in r["cells"]]
    assert "별첨 1\n학칙 <제3조> & 세칙" in texts


# ───────────── the rules' texts (R-10) ─────────────


def texts(data: ReportData) -> str:
    return "\n".join(_text(p) for p in document(data)["word/document.xml"].iter(W + "p"))


def test_the_criteria_follow_the_rules() -> None:
    rules = sample_ctx("monitoring").rules
    before = texts(report())
    assert before.count("40% 이상") == 2 and "70~80% 이상" in before and "[4년제/대학원대]6~8% 미만" in before
    changed = [dataclasses.replace(r, value=Decimal("42.5")) if r.indicator == "LANG_NEW" else
               dataclasses.replace(r, value_text="(새 산식)") if (r.indicator, r.variant) == ("REPORT_FORMULA", "dropout")
               else r for r in rules.rules]
    after = texts(report(rules=dataclasses.replace(rules, rules=changed, _cache={})))
    assert "42.5% 이상" in after and after.count("40% 이상") == 1
    assert after.count("(새 산식)") == 2 and "(①/②)*100" not in after


def test_other_years_and_school_types() -> None:
    for year in seed_years():
        for school_type in ("univ4", "college", "grad_univ"):
            for track in TRACKS:
                rules = seed_ruleset(track=track, school_type=school_type, year=year)
                text = texts(report(track, rules=rules, year=year, campus="branch"))
                assert {"univ4": "대학", "college": "전문대학", "grad_univ": "대학원대학"}[school_type] in text.split("\n")
                assert "분교" in text.split("\n") and "본교" in text and "${" not in text and str(year) in text
    old = texts(report("survey", rules=seed_ruleset(track="survey", school_type="univ4", year=2025), year=2025))
    assert "10% 미만" in old and "TOEFL 530 이상 또는\nIBT 59 이상" in old and "(2024/2)" in old


def test_a_rule_the_report_needs_is_not_left_out_silently() -> None:
    rules = sample_ctx("monitoring").rules
    with pytest.raises(LookupError):
        rule_text(rules, {"indicator": "NO_SUCH_RULE"})
    # a year closed before the 산식 rules existed
    old = dataclasses.replace(rules, rules=[r for r in rules.rules if r.indicator != "REPORT_FORMULA"], _cache={})
    assert formula_text(old, "lang_new.before") == "{(①+②+③+④)/(⑤+⑥)}*100"


# ───────────── the values (R-06) ─────────────


def test_the_cells_are_in_the_order_of_the_official_workbook() -> None:
    """①~⑩: the 02 workbook's cells from left to right (form_cell_map) are the report's from left to right."""
    def column(cell: str) -> int:
        letters = re.match(r"[A-Z]+", cell).group()
        return sum((ord(c) - 64) * 26 ** i for i, c in enumerate(reversed(letters)))

    for track in TRACKS:
        official: dict[tuple, list] = {}
        for r in load_seed_cell_map(2026):
            if r["track"] == track and r["indicator"] in ("tuition", "lang_new", "lang_enrolled") and re.fullmatch(
                    r"[b-g]|[nd]\d", r["field"]):
                official.setdefault((r["indicator"], r["stage"]), []).append((column(r["cell"]), r["field"]))
        shown: dict[tuple, list] = {}
        for b in template.load(track)["body"]:
            for c in (c for r in b.get("rows", []) for c in r["cells"] if "value" in c):
                indicator, _, rest = c["value"].partition(".")
                stage, _, name = rest.partition(".")
                if name and indicator != "dropout":
                    shown.setdefault((indicator, stage), []).append(name)
        assert shown.keys() == official.keys() and len(shown) == 6
        for key, names in shown.items():
            assert names == [f for _, f in sorted(official[key])] + ["ratio"], (track, key)


def value(status=ResultStatus.OK, ratio=None, indicator=Indicator.TUITION, **cells) -> IndicatorValue:
    return IndicatorValue(indicator, "before", status, ratio=ratio and Decimal(ratio), cells=cells)


def test_blank_zero_and_not_computable_are_told_apart() -> None:
    assert shown_values(value(ratio="87.5", b=1200, d=0)) == {"b": "1,200", "d": "0", "ratio": "87.50"}
    assert shown_values(value(ResultStatus.NOT_COMPUTABLE, b=0, c=0)) == {"b": "0", "c": "0", "ratio": "-"}
    assert shown_values(value(ResultStatus.EXCLUDED, b=0)) == {}
    assert shown_values(value(ResultStatus.MISSING_INPUT, b=0)) == {}
    assert shown_values(value(ResultStatus.MISSING_INPUT, ratio="87.97", b=3)) == {"b": "3", "ratio": "87.97"}  # 확정 불가
    nobody = value(ResultStatus.NOT_COMPUTABLE, indicator=Indicator.LANG_NEW, n1=0, d1=0, d2=0)
    assert shown_values(nobody) == {}  # a school without 신입: the cells stay, empty


def value_rows(track, outcomes, **kwargs) -> list[list[str]]:
    """The texts of every table's last row."""
    return [[cell_text(c) for c in b["rows"][-1]["cells"]]
            for b in blocks(document(report(track, outcomes, cover=False, **kwargs))["word/document.xml"]) if "rows" in b]


def test_both_stages_are_in_the_tables() -> None:
    data = sample_data()
    data.dropout = DropoutDisclosureIn(1360, 1, None, None)
    for no in ("S09",):
        data.students[no] = dataclasses.replace(data.students[no], enrollment_status="자퇴",
                                                status_changed_on=date(2025, 6, 1))
    data.claims_dropout = [DropoutClaimIn("S09", 1, "2025-1", None, True)]
    data.tuition = [dataclasses.replace(t, is_claim=t.row_no == 1, claim_reason=1 if t.row_no == 1 else None,
                                        billed_amount=5_000_000 if t.row_no == 1 else t.billed_amount)
                    for t in data.tuition]
    calc = calculate(data, sample_ctx("monitoring"))
    rows = value_rows("monitoring", calc.outcomes)
    assert ["1", "1,360", "0.07"] in rows and ["0", "1,360", "0.00"] in rows
    tuition = [r for r in rows if len(r) == 7 and r[3] == "2,000"]
    assert [r[0] for r in tuition] == ["8", "9"]  # S09 left
    for stage, row in zip(("before", "after"), tuition, strict=True):
        assert row[-1] == f"{getattr(calc.outcomes['tuition'], stage).ratio:.2f}"


def law(programs: int, attendance: list[tuple[int, int]], **claims):
    """``attendance``: (student, program)."""
    data = sample_data()
    data.law_programs = [LawProgramIn(f"P{i}", f"교육{i}", date(2025, 5, i), 60, True, "폭력예방")
                         for i in range(1, programs + 1)]
    data.law_attendance = [LawAttendanceIn(n, f"S{s:02d}", f"P{p}", True, **claims.get(f"S{s:02d}", {}))
                           for n, (s, p) in enumerate(attendance, 1)]
    return calculate(data, sample_ctx("survey")).outcomes


def law_rows(outcomes, track="survey") -> list[list[str]]:
    found = [b for b in blocks(document(report(track, outcomes, cover=False))["word/document.xml"])
             if "rows" in b and "참여학생수" in "".join(cell_text(c) for c in b["rows"][0]["cells"])]
    return [[cell_text(c) for c in r["cells"]] for r in found[0]["rows"][1:]]


def test_the_law_table_has_a_row_per_program_and_counts_a_student_once() -> None:
    rows = law_rows(law(3, [(4, 1), (5, 1), (5, 2), (6, 2), (6, 3)]))
    assert [r[1] for r in rows] == ["교육1", "교육2", "교육3", "소계"] and rows[0][2] == "폭력예방"
    assert [r[4] for r in rows[:3]] == ["2 (B)", "1 (C)", "0 (D)"] and rows[3][3] == "3 (E=B+C+D)"
    assert (rows[0][3], rows[0][5]) == ("6 (A)", "50.00\nF=(E/A)×100")
    two = law_rows(law(2, [(4, 1), (5, 2)]), "monitoring")
    assert [r[4] for r in two[:2]] == ["1 (B)", "1 (C)"] and (two[2][3], two[0][5]) == ("2 (D=B+C)", "33.33\nE=(D/A)×100")
    one = law_rows(law(1, [(4, 1)]))  # the sample's two rows stay
    assert [r[4] for r in one[:2]] == ["1 (B)", "C"] and one[1][1:3] == ["", ""] and one[2][3] == "1 (D=B+C)"
    none = law_rows({})
    assert [r[4] for r in none[:2]] == ["B", "C"] and (none[2][3], none[0][3], none[0][5]) == ("D=B+C", "A", "E=(D/A)×100")


# ───────────── 소명 내용 (WO-27) ─────────────


def test_the_claims_are_counted_by_reason_without_names() -> None:
    data = sample_data()
    marks = {1: (1, None), 2: (1, None), 3: (4, "환율  차이\n확인")}
    data.tuition = [dataclasses.replace(t, is_claim=True, claim_reason=marks[t.row_no][0], claim_memo=marks[t.row_no][1])
                    if t.row_no in marks else t for t in data.tuition]
    outcome = calculate(data, sample_ctx("monitoring")).outcomes["tuition"]
    sentence = claim_sentence("tuition", outcome)
    assert sentence == f"기준일 이후 납부 2명, 기타 1명(환율 차이 확인) {ROSTER_NOTE}"
    lines = texts(report(outcomes={"tuition": outcome})).split("\n")
    note = next(i for i, line in enumerate(lines) if sentence in line)
    blocks = build(report(outcomes={"tuition": outcome}))["sections"][-1]["blocks"]
    at = next(i for i, b in enumerate(blocks) if b.get("text") == sentence)
    assert blocks[at - 1]["keep_next"] and "소명 내용" in blocks[at - 1]["text"]
    assert lines[note - 1] == "  - 소명 내용 (선택) (※ 구체적으로 기술하고, 소명 증빙자료는 별도 파일로 제출)"
    assert claim_sentence("tuition", calculate(sample_data(), sample_ctx()).outcomes["tuition"]) == ""


def test_a_law_claim_says_what_it_changes_because_there_is_no_second_table() -> None:
    outcomes = law(1, [(4, 1), (5, 1)], S05={"is_claim": True, "claim_reason": 1, "claim_evidence": True})
    assert claim_sentence("law_edu", outcomes["law_edu"]) == (
        f"입학 전 이수 1명. 소명 반영 시 참여학생수 1명 → 2명, 이수율 16.67% → 33.33% {ROSTER_NOTE}")
    rows = law_rows(outcomes)
    assert rows[0][4] == "1 (B)" and rows[0][5].startswith("16.67")  # 소명 전 값


def test_dropout_and_language_claims() -> None:
    data = sample_data()
    data.dropout = DropoutDisclosureIn(100, 3, None, None)
    for no in ("S07", "S08", "S09"):
        data.students[no] = dataclasses.replace(data.students[no], enrollment_status="자퇴",
                                                status_changed_on=date(2025, 6, 1))
    data.claims_dropout = [DropoutClaimIn("S07", 1, "2025-1", None, True), DropoutClaimIn("S08", 1, "2025-1", None, True),
                           DropoutClaimIn("S09", 2, "2025-1", None, True)]
    calc = calculate(data, sample_ctx("monitoring"))
    assert claim_sentence("dropout", calc.outcomes["dropout"]) == f"2학기 미만 수료자 2명, 편입·재입학 1명 {ROSTER_NOTE}"
    data = sample_data()
    data.scores = [s for s in data.scores if s.student_no not in ("S08", "S09")]
    data.claims_enrolled = [type(data.claims_new[0])(no, code, other_reason=why, has_evidence=True)
                            for no, code, why in (("S08", 9, "해외 파견"), ("S09", 5, None))]
    calc = calculate(data, sample_ctx("monitoring"))
    assert claim_sentence("lang_enrolled", calc.outcomes["lang_enrolled"]) == (
        f"⑤ 국내 학교 졸업 1명, ⑨ 기타 1명(해외 파견) {ROSTER_NOTE}")
    for track in TRACKS:  # 신입 has no 소명 내용 line of its own
        assert "lang_new" not in {b.get("claims") for b in template.load(track)["body"]}
