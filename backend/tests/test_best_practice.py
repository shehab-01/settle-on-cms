"""우수사례 보고서 (WO-31): the 표지 on the 재단's own page, and the table of the values. No database."""

from __future__ import annotations

import zipfile
from dataclasses import astuple, replace
from io import BytesIO

import pytest
from lxml import etree

from api.services import report_hwpx
from api.services.report_hwpx import P
from ieqas.reports import best_practice
from ieqas.reports.content import Report, file_name
from tests.ieqas_sample import sample_ctx
from tests.report_files import SECTION, lines, report, tables
from tests.test_report_hwpx import full


def cover(school_type="univ4", **kwargs):
    data = report("new", rules=sample_ctx("new", school_type).rules, **kwargs)
    made = zipfile.ZipFile(BytesIO(report_hwpx.write(Report(data), "표지", "best_practice")))
    assert made.testzip() is None and made.namelist()[0] == "mimetype"
    return etree.fromstring(made.read(SECTION))


@pytest.mark.parametrize(("inputs", "marks"), [({"mark.open": "●"}, "공개(●)비공개(   )"), ({"mark.closed": "×"}, "공개(   )비공개(×)")])
def test_the_cover_has_the_words_of_the_form_in_their_order(inputs, marks) -> None:
    root = cover("college", school="한국 & 대학교", campus="branch", year=2027, inputs=inputs)
    assert lines(root) == ["『교육국제화역량 인증제 및 외국인 유학생 유치·관리 실태조사』", "우수사례 보고서", "2027", "한국 & 대학교"]
    [table] = tables(root)
    assert table == {(0, 0): "학교\n구분", (0, 1): "전문대학", (0, 2): "본교\n분교", (0, 3): "분교", (0, 4): "학교실명\n공개여부", (0, 5): marks}


def test_the_cover_is_one_page_without_the_guide() -> None:
    root = cover()
    assert not [p for p in root.iter(f"{P}p") if p.get("pageBreak") == "1"]
    words = "".join(root.itertext())
    assert "작성방법" not in words and "${" not in words and "# 보고서" not in words and "서식" not in words


@pytest.mark.parametrize("track", ["new", "monitoring", "survey"])
def test_the_values_are_those_of_the_indicator_screens(track) -> None:
    outcomes, ctx = full(track), sample_ctx(track)
    found = {r.name: r for r in best_practice.rows(outcomes, ctx)}
    assert ("중도탈락률" in found) == (track != "survey")
    r = found["한국법령 이해교육 이수율"]
    assert (r.number, r.period, r.counts_before, r.before, r.counts_after, r.after) == (
        "Ⅰ-4", "2025.3.1.~2026.2.28. (재학 2025.4.1.)", "이수 1명 / 재학 6명", "16.67", "이수 2명 / 재학 6명", "33.33")
    r = found["외국인 유학생 등록금 부담률"]
    assert r.period == "2025-2학기 (2025.10.1. 기준), 2026-1학기 (2026.4.1. 기준)" and "외국인 9명: 납입 36,000천원" in r.counts_after
    assert found["유학생 공인 언어능력 (재학)"].counts_before == "기준 충족 8명 / 전체 9명"
    assert found["불법체류율"].note.startswith("참고용")
    for r in found.values():
        assert all(astuple(r)[:-1]), r
    later = best_practice.rows(outcomes, replace(ctx, tuition_basis_option="option2"))
    assert "2025.12.31." in next(r.period for r in later if r.number == "Ⅰ-3")


def test_no_input_is_said_and_not_shown_as_zero() -> None:
    from ieqas.pipeline import TenantData, calculate
    found = best_practice.rows(calculate(TenantData(), ctx := sample_ctx("new")).outcomes, ctx)
    empty = [r for r in found if r.name != "불법체류율"]
    assert len(empty) == 5
    for r in empty:
        assert (r.counts_before, r.before, r.counts_after, r.after) == ("",) * 4 and r.note in ("입력된 값 없음", "해당 없음"), r


def test_the_period_is_the_one_of_the_form_of_the_year() -> None:
    assert best_practice.period_of_form(2026) == "2025.9.1.~2026.8.31." and best_practice.period_of_form(2027) is None


def test_the_files_have_their_names() -> None:
    data = report("new", school="한국/대학교", draft=True)
    assert file_name(data, "best_practice_cover") == "한국 대학교_2026_우수사례_표지_초안.hwpx"
    assert file_name(replace(data, draft=False), "best_practice_values") == "한국 대학교_2026_우수사례_근거자료.xlsx"
