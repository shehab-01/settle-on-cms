"""The .hwpx of the 정량지표 보고서 (api/services/report_hwpx.py, ieqas/reports/*.hwpx): 재단's own form, filled, with the texts
of the samples the CEO confirmed. test_report_content.py checks the values. No database.
"""

from __future__ import annotations

import dataclasses
import re
import zipfile
from datetime import date

import pytest
from lxml import etree

from api.services import report_hwpx
from api.services.report_hwpx import P, _text
from ieqas.calc.dropout import DropoutClaimIn, DropoutDisclosureIn
from ieqas.calc.law_edu import LawAttendanceIn, LawProgramIn
from ieqas.pipeline import calculate
from ieqas.qualitative import CODES
from ieqas.reports.content import TRACKS, claim_sentence, settings
from tests.ieqas_sample import sample_ctx, sample_data
from tests.report_files import SECTION, cells, form_names, lines, package, plain, report, sample, section, tables, texts

H = "{http://www.hancom.co.kr/hwpml/2011/head}"

def full(track: str, programs: int = 3):
    """Outcomes with a number in every table and a 소명 in every indicator."""
    data = sample_data()
    data.dropout = DropoutDisclosureIn(1360, 1, None, None)
    data.students["S09"] = dataclasses.replace(data.students["S09"], enrollment_status="자퇴",
                                               status_changed_on=date(2025, 6, 1))
    data.claims_dropout = [DropoutClaimIn("S09", 1, "2025-1", None, True)]
    data.tuition = [dataclasses.replace(t, is_claim=True, claim_reason=4, claim_memo="환율 <차이> & ${year}")
                    if t.row_no == 1 else t for t in data.tuition]
    data.law_programs = [LawProgramIn(f"P{i}", f"교육{i}", date(2025, 5, i), 60, True, "폭력예방")
                         for i in range(1, programs + 1)]
    data.law_attendance = [LawAttendanceIn(1, "S04", "P1", True), LawAttendanceIn(
        2, "S05", "P1", True, is_claim=True, claim_reason=1, claim_evidence=True)]
    data.claims_enrolled = [type(data.claims_new[0])("S08", 9, other_reason="해외 파견", has_evidence=True)]
    data.scores = [s for s in data.scores if s.student_no != "S08"]
    return calculate(data, sample_ctx(track)).outcomes


def test_a_blank_report_has_the_texts_of_the_samples() -> None:
    """The widths and lines are 재단's own; what is meant to differ from the samples is taken out here."""
    for track in ("monitoring", "survey"):  # there is none for the 신규인증: test_report_new.py
        root = section(report(track))
        made = [plain(t) for t in lines(root)]
        found = [t for table in tables(root) if (t := [plain(x) for _, x in sorted(table.items()) if plain(x)])]
        found = found[next(i for i, t in enumerate(found) if t[0] == "학교구분"):]
        wanted, wanted_tables = sample(track)
        if track == "monitoring":
            checklist, common = made.pop(0), made.pop()
            assert checklist.startswith("※신청전체크리스트") and common.startswith("∙(공통)")  # the staff write these
            assert found.pop()[0].startswith("【작성방법】1)신입생,재학생의졸업요건")
            assert [found[9].pop(i) for i in (15, 11)] == ["40%이상"] * 2  # the sample left them empty
        assert found.pop(0) == ["학교구분", "대학", "본교분교", "본교"] and wanted_tables.pop(0)[0] == "학교구분"
        assert "".join(made) == "".join(wanted)  # 재단's form has some lines in one paragraph
        assert [sorted(t) for t in found] == [sorted(t) for t in wanted_tables]


@pytest.mark.parametrize("track", TRACKS)
@pytest.mark.parametrize("programs", [0, 1, 2, 3, 7])
def test_the_cells_of_every_table_fill_it_exactly(track, programs) -> None:
    root = section(report(track, full(track, programs) if programs else {}))
    for table in root.iter(f"{P}tbl"):
        covered = [
            (int(at.get("rowAddr")) + r, int(at.get("colAddr")) + c)
            for tc in table.iterfind(f"{P}tr/{P}tc")
            for at, span in [(tc.find(f"{P}cellAddr"), tc.find(f"{P}cellSpan"))]
            for r in range(int(span.get("rowSpan"))) for c in range(int(span.get("colSpan")))]
        size = int(table.get("rowCnt")), int(table.get("colCnt"))
        assert len(table.findall(f"{P}tr")) == size[0]
        assert sorted(covered) == [(r, c) for r in range(size[0]) for c in range(size[1])]


@pytest.mark.parametrize("track", TRACKS)
def test_the_form_names_every_value_of_the_report(track) -> None:
    """A form prepared for another year must not lose a cell, or have a name nobody knows."""
    language = {f"{k}.{stage}.{name}" for k, before in (("lang_new", 4), ("lang_enrolled", 6))
                for stage, count in (("before", before), ("after", 8))
                for name in ("d1", "d2", "ratio", *(f"n{i}" for i in range(1, count + 1)))}
    tuition = {f"tuition.{stage}.{name}" for stage in ("before", "after") for name in (*"bcdefg", "ratio")}
    law = {"law.enrolled", "law.subtotal", "law.rate", "program.name", "program.topic", "program.count"}
    formulas = {"formula.tuition", *(f"formula.lang_{k}.{stage}" for k in ("new", "enrolled") for stage in ("before", "after"))}
    wanted = language | tuition | law | formulas | {
        "draft", "school", "school_type", "campus", "year", "claims.tuition", "claims.law_edu"}
    wanted.add("claims.language" if track == "new" else "claims.lang_enrolled")
    if track == "new":
        wanted |= {"input.video30_rule", "yy", "for.univ4.grad_univ", "for.college", "for.all"}
        wanted |= {f"qualitative.{code}" for code in CODES}
    if track in ("new", "monitoring"):
        wanted |= {f"dropout.{stage}.{name}" for stage in ("before", "after") for name in ("dropped", "enrolled", "ratio")}
        wanted |= {"claims.dropout", "formula.dropout"}
        rules = set(settings()["rules"]) - {"tuition_univ", "tuition_college"}
    else:
        wanted |= {"input.video30_rule", "last_year"}
        rules = set(settings()["rules"]) - {"tuition", "dropout_univ", "dropout_college"}
    assert set(form_names(track)) == wanted | rules
    form = etree.fromstring(zipfile.ZipFile(report_hwpx.FORMS / f"{track}.hwpx").read(SECTION))
    assert not re.search(r"20\d\d", "".join(_text(p) for p in form.iter(f"{P}p")))  # every year is a name


@pytest.mark.parametrize("track", TRACKS)
def test_the_pages_the_school_fills_in_come_with_the_cover_only(track) -> None:
    whole, body = section(report(track, year=2027, school="가나대학교", campus="branch")), section(report(track, cover=False))
    text = plain(texts(report(track, year=2027)))
    assert "『2027년교육국제화역량인증제』" in text and "신청및서약서" in text and "체크리스트" in text
    assert "2026" not in text.replace("(2026/2)", "").replace("직전년도(2026년)", "")
    outside = lines(whole)
    assert "가나대학교" in outside and "2027" in outside and not [x for x in outside if x.startswith("#")]
    cover = next(c for t in whole.iter(f"{P}tbl") if (c := cells(t)).get((0, 0), "").startswith("학교\n구분"))
    assert [cover[0, i] for i in range(4)] == ["학교\n구분", "대학", "본교\n분교", "분교"]

    assert "체크리스트" not in "".join(_text(p) for p in body.iter(f"{P}p")) and "목차" not in map(plain, lines(body))
    pages = body.findall(f"{P}p")
    assert pages[0].get("pageBreak") == "0" and pages[0].find(f"{P}run")[0].tag == f"{P}secPr"
    for root in (whole, body):  # one page setting, one page number, and the body is page 1
        assert [len(list(root.iter(P + tag))) for tag in ("secPr", "pageNum", "newNum")] == [1, 1, 1]
        guides = [t for t in root.iter(f"{P}tbl") if cells(t).get((0, 0), "").startswith("【작성방법】")]
        assert len(guides) == (track == "monitoring")  # only the one of (공통), which the staff write
    assert not list(body.iter(f"{P}pageHiding"))


def test_the_first_page_of_the_survey_has_room_for_a_long_claim_sentence() -> None:
    """Its empty lines are 5pt high: with 재단's 10pt, a 소명 내용 of two lines ended on an almost empty page 2."""
    made = package(report("survey"))
    height = {c.get("id"): int(c.get("height")) for c in etree.fromstring(made.read("Contents/header.xml")).iter(H + "charPr")}
    pages = etree.fromstring(made.read(SECTION)).findall(P + "p")
    begin = next(i for i, p in enumerate(pages) if next(p.iter(P + "newNum"), None) is not None)
    end = next(i for i, p in enumerate(pages) if i > begin and p.get("pageBreak") == "1")
    empty = [p for p in pages[begin + 1:end] if not _text(p).strip() and next(p.iter(P + "tbl"), None) is None]
    assert len(empty) == 3 and {height[r.get("charPrIDRef")] for p in empty for r in p.findall(P + "run")} == {500}


@pytest.mark.parametrize("track", TRACKS)
def test_every_page_of_a_draft_says_so(track) -> None:
    for cover in (True, False):
        [header] = section(report(track, draft=True, cover=cover)).iter(f"{P}header")
        assert "".join(header.itertext()) == "초안 · 확인용 — 제출용 값이 아닙니다" and header.get("applyPageType") == "BOTH"
        root = section(report(track, cover=cover))
        assert not list(root.iter(f"{P}header")) and "초안" not in "".join(root.itertext())


@pytest.mark.parametrize("track", TRACKS)
def test_the_package_is_one_hangul_opens(track) -> None:
    made = package(report(track, full(track), draft=True))
    first = made.infolist()[0]
    assert (first.filename, first.compress_type) == ("mimetype", zipfile.ZIP_STORED)
    assert made.read("mimetype") == b"application/hwp+zip" and made.testzip() is None
    assert made.read("Preview/PrvText.txt").decode() == "보고서"
    about = etree.fromstring(made.read("Contents/content.hpf"))
    known = {e.get("name", etree.QName(e).localname): e.text for e in about[0]}
    assert (known["title"], known["creator"], known["lastsaveby"]) == ("보고서", "SettleOn", "SettleOn")
    listed = {e.get("href") for e in about.iter("{*}item")}
    assert listed <= set(made.namelist())
    head = etree.fromstring(made.read("Contents/header.xml"))
    root = etree.fromstring(made.read(SECTION))
    for tag, attribute in (("paraPr", "paraPrIDRef"), ("charPr", "charPrIDRef"), ("borderFill", "borderFillIDRef")):
        items = [e.get("id") for e in head.iter(H + tag)]
        assert len(set(items)) == len(items) == int(next(head.iter(H + tag)).getparent().get("itemCnt"))
        assert {e.get(attribute) for e in root.iter() if e.get(attribute)} <= set(items)


def test_what_a_school_types_is_only_text() -> None:
    typed = "별첨\x0b 1\n${school} <제3조> & 세칙\ud800\n${없는 이름}"
    root = section(report("survey", inputs={"video30_rule": typed}, school="${year}대"))
    in_tables = [t for table in tables(root) for t in table.values()]
    assert "별첨 1\n${school} <제3조> & 세칙\n${없는 이름}" in in_tables and "${year}대" in lines(root)
    outcomes = full("monitoring")
    assert claim_sentence("tuition", outcomes["tuition"]) in lines(section(report(outcomes=outcomes)))


@pytest.mark.parametrize("track", TRACKS)
def test_hangul_lays_out_again_only_what_a_value_changed(track) -> None:
    root = section(report(track, full(track), school="가나대학교"))
    kept = {plain(_text(p)) for p in root.iter(f"{P}p") if p.find(f"{P}linesegarray") is not None}
    changed = [p for p in root.iter(f"{P}p") if p.find(f"{P}linesegarray") is None]
    assert {"⑥대학원", "2026", "TOPIK4급이상학생수", "※【산식】{(①+②+③+④)/(⑤+⑥)}*100"} <= kept
    values = {"97.22", "8,000,000", "교육3", "0(D)", "가나대학교", "J=(I/A)×100", "F=(E/A)×100"}
    assert not values & kept and values & {plain(_text(p)) for p in changed}
    for p in changed:  # what is around it can grow too
        assert all(q.find(f"{P}linesegarray") is None for q in p.iterancestors(f"{P}p"))


def test_a_name_the_form_has_in_pieces_is_not_left_in_silently() -> None:
    p = etree.fromstring(f'<p xmlns="{P[1:-1]}"><run><t>${{ye</t></run><run><t>ar}}</t></run></p>')
    with pytest.raises(ValueError, match="one piece"):
        report_hwpx._fill(p, lambda name: "2026")
