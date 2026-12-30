"""The 신규인증 report (WO-33, 6): 재단's 서식1 with the values, and the 정성 texts in their places. No database."""

from __future__ import annotations

import random
import re

import pytest
from lxml import etree

from api.services.report_hwpx import P, _text
from api.services.report_qualitative import NUMBER, C, H
from ieqas.qualitative import CODES, indicators
from ieqas.qualitative.grid import grid
from ieqas.qualitative.printed import NOTHING, Picture, Written, blocks, headings, is_missing, same
from tests.ieqas_sample import sample_ctx
from tests.report_files import SECTION, cells, lines, package, report, section, tables, texts
from tests.test_qualitative import IMG, doc, p, png
from tests.test_report_hwpx import full

NO_STYLE = "4294967295"  # 한글's own way to say none
MISSING = "[미작성: 정성 실적 자료에서 입력]"


def li(*content) -> dict:
    return {"type": "listItem", "content": list(content)}


def listed(kind, *items) -> dict:
    return {"type": kind, "content": [i if i["type"] == "listItem" else li(i) for i in items]}


def cell(text="", cols=1, rows=1, head=False) -> dict:
    return {"type": "tableHeader" if head else "tableCell", "attrs": {"colspan": cols, "rowspan": rows},
            "content": [text if isinstance(text, dict) else p(text) if text else p()]}


def table(*rows) -> dict:
    return {"type": "table", "content": [{"type": "tableRow", **({"content": list(r)} if r else {})} for r in rows]}


def new(school="univ4", **kwargs):
    return report("new", kwargs.pop("outcomes", None), rules=sample_ctx("new", school).rules, **kwargs)


def body_of(written: dict, **kwargs):
    return section(new(qualitative=written, cover=False, **kwargs))


def part(root, start: str, end: str) -> list[str]:
    """The lines from one heading of the form to the next."""
    found = lines(root)
    return found[found.index(start) + 1:found.index(end)]


# ───────────── the form ─────────────


def test_the_contents_and_the_headings_are_those_of_the_form() -> None:
    found = lines(section(new()))
    begin = next(i for i, t in enumerate(found) if t.replace(" ", "") == "목차")
    assert [re.sub(r"\s+", " ", t) for t in found[begin + 1:begin + 16]] == [
        "Ⅰ. 전략 및 선발", "1. 국제화 사업계획 및 인프라", "2. 학생 선발 및 입학 적절성", "3. 외국인 유학생 등록금 부담률",
        "Ⅱ. 유학생 지원", "1. 한국법령 이해교육 실시", "2. 외국인 유학생 학업지원/외국인 유학생 학업지원 및 산학협력 노력",
        "3. 외국인 유학생 생활 및 진로지원",
        "Ⅲ. 유학생 관리 및 성과", "1. 중도탈락률", "2. 유학생 공인 언어능력(신입/재학/공통)", "3. 유학생 만족도 및 관리",
        "[별첨1] 엑셀자료(필수)", "[별첨2] 증빙자료(필수)", "[별첨3] 소명_증빙자료(선택)"]
    assert not [t for t in found if t.startswith("#") or "작성방법" in t]


@pytest.mark.parametrize(("school", "name", "columns"), [
    ("univ4", "외국인 유학생 학업지원", ["학부", "대학원"]), ("grad_univ", "외국인 유학생 학업지원", ["학부", "대학원"]),
    ("college", "외국인 유학생 학업지원 및 산학협력 노력", ["전문대"])])
def test_the_school_gets_its_own_variant_of_the_support_part(school, name, columns) -> None:
    root = section(new(school, inputs={"video30_rule": "학칙 제35조\n제2항"}))
    criteria = [t for t in tables(root) if t.get((0, 0), "").strip() == "B" and name in t.values()]
    assert len(criteria) == 1 and [t for (r, _), t in sorted(criteria[0].items()) if r == 1] == columns
    assert [t[1, 0] for t in tables(root) if t.get((0, 0)) == "제정(규정제출)"] == ["학칙 제35조\n제2항"]
    whole = "".join(texts(new(school)))
    assert "${" not in whole and whole.count(MISSING) == 6 and "4년제/대학원대\n" not in whole


def test_every_place_says_when_nothing_was_written() -> None:
    root = body_of({}, outcomes=full("new"))
    assert lines(root).count(MISSING) == len(CODES)
    assert part(root, "2. 학생선발 및 입학 적절성", "3. 외국인 유학생 등록금 부담률") == ["※ 인증대학기준", MISSING]
    after = lines(root)[lines(root).index("∙ (공통) 신입생, 재학생의 졸업 요건 반영 등 학위과정 언어 능력 관리의 적절성") + 1]
    assert after == MISSING  # after the tables of 신입 and 재학


def test_not_applicable_prints_the_phrase_and_the_reason() -> None:
    root = body_of({"2-3": Written(doc(p("쓰던 글")), True, " 기숙사가 없음\n\n둘째 줄 ")})
    assert part(root, "3. 외국인 유학생 생활 및 진로 지원", "1. 중도탈락률")[1:] == [
        "∙ 유학생 프로그램 운영방식 및 운영지원", "해당사항 없음", "사유: 기숙사가 없음", "둘째 줄"]
    assert is_missing(Written(doc(p("쓰던 글")), True, " ")) and is_missing(NOTHING) and is_missing(Written(doc(p(" "), p())))


# ───────────── the texts ─────────────


def test_a_typed_heading_of_the_form_is_printed_as_the_form_has_it() -> None:
    six = {i["code"]: headings(i) for i in indicators("univ4", 2026)}
    assert six["1-1"][same("1) 사업목표의  적절성")] == "∙ 사업목표의 적절성"
    assert six["1-1"][same("- 국제업무담당조직 예산 비율")] == "  - 국제업무담당조직 예산 비율"
    assert same("유학생 기숙사 운영") in six["2-3"] and "" not in {k for h in six.values() for k in h}
    root = body_of({"1-1": Written(doc(p("가. 사업목표의 적절성"), p("목표 글"), p("조직구성의 적절성은 좋다"))),
                    "2-2": Written(doc(p("유학생 프로그램 운영방식 및 운영지원"), p("운영 글"))),
                    "3-2": Written(doc(p("TOPIK 4급")))})
    assert part(root, "1. 국제화 사업계획 및 인프라(조직･예산)", "2. 학생선발 및 입학 적절성")[1:] == [
        "∙ 사업목표의 적절성", "목표 글", "조직구성의 적절성은 좋다"]
    assert lines(root).count("∙ 유학생 프로그램 운영방식 및 운영지원") == 2  # Ⅱ-2, not twice, and Ⅱ-3


def styles(made) -> tuple[dict, dict]:
    head = etree.fromstring(made.read("Contents/header.xml"))
    return ({c.get("id"): c for c in head.iter(f"{H}charPr")}, {c.get("id"): c for c in head.iter(f"{H}paraPr")})


def test_the_texts_have_the_size_and_the_font_of_the_guideline() -> None:
    written = Written(doc(
        {"type": "paragraph", "content": [{"type": "text", "text": "본문 "}, {"type": "text", "text": "굵게", "marks": [{"type": "bold"}]},
                                          {"type": "hardBreak"}, {"type": "text", "text": "다음 줄\t끝"}]},
        table([cell("머리", head=True)], [cell("칸 글")])))
    made = package(new(qualitative={"1-2": written}))
    root, (chars, _) = etree.fromstring(made.read(SECTION)), styles(made)
    head = etree.fromstring(made.read("Contents/header.xml"))
    font = {f.get("lang").lower(): next(x.get("id") for x in f if x.get("face") == "휴먼명조") for f in head.iter(f"{H}fontface")}

    def style(text):
        run = next(r for r in root.iter(f"{P}run") if "".join("".join(t.itertext()) for t in r.findall(f"{P}t")).startswith(text))
        c = chars[run.get("charPrIDRef")]
        assert dict(c.find(f"{H}fontRef").attrib) == font and set(c.find(f"{H}ratio").attrib.values()) == {"100"}
        return c.get("height"), c.find(f"{H}bold") is not None
    assert [style(t) for t in ("본문", "굵게", "다음 줄", "머리", "칸 글")] == [
        ("1200", False), ("1200", True), ("1200", False), ("1100", True), ("1100", False)]
    [line] = [q for q in root.iter(f"{P}p") if _text(q).startswith("본문 굵게")]
    assert _text(line) == "본문 굵게다음 줄 끝" and len(list(line.iter(f"{P}lineBreak"))) == 1


def test_lists_have_their_marks_and_go_further_in() -> None:
    inner = listed("bulletList", p("안"))
    written = Written(doc(listed("bulletList", li(p("하나"), inner, p("이어서"))), listed("orderedList", *map(p, "가나다라마바사아자차"))))
    made = package(new(qualitative={"1-2": written}, cover=False))
    root, (_, paras) = etree.fromstring(made.read(SECTION)), styles(made)

    def shape(end):
        q = next(q for q in root.findall(f"{P}p") if _text(q).endswith(end) and len(_text(q)) < 5)
        margin = next(paras[q.get("paraPrIDRef")].iter(f"{H}margin"))
        return _text(q), *(int(margin.find(C + name).get("value")) for name in ("left", "intent")), len(list(q.iter(f"{P}tab")))
    assert [shape(t) for t in ("하나", "안", "이어서")] == [("•하나", 0, -1200, 1), ("-안", 1200, -1200, 1), ("이어서", 1200, 0, 0)]
    assert [shape(t) for t in ("가", "차")] == [("1.가", 0, -2400, 1), ("10.차", 0, -2400, 1)]


def fills(g) -> None:
    covered = [(c.row + i, c.col + j) for c in g.cells for i in range(c.rows) for j in range(c.cols)]
    assert sorted(covered) == [(r, c) for r in range(g.rows) for c in range(g.cols)]
    assert {c.row for c in g.cells} == set(range(g.rows))  # no row, no column without a cell of its own
    assert {c.col for c in g.cells} == set(range(g.cols))


def test_the_grid_has_no_gap_whatever_was_pasted() -> None:
    g = grid(table([cell("a", rows=2), cell("b", cols=2)], [cell("c"), cell("d")], [cell("e")]))
    assert [(c.row, c.col, c.rows, c.cols) for c in g.cells] == [
        (0, 0, 2, 1), (0, 1, 1, 2), (1, 1, 1, 1), (1, 2, 1, 1), (2, 0, 1, 1), (2, 1, 1, 1), (2, 2, 1, 1)]
    g = grid(table([cell("a", rows=3), cell("b", rows=2)], [], [cell("c", cols=5)]))  # the second row holds nothing
    assert (g.rows, g.cols, len(g.cells)) == (2, 2, 3)
    chance = random.Random(4)
    for _ in range(300):
        made = [[cell("x", chance.choice((1, 1, 2, 3)), chance.choice((1, 1, 2, 9))) for _ in range(chance.randint(0, 5))]
                for _ in range(chance.randint(1, 6))]
        if any(made):
            fills(grid(table(*made)))


def test_a_table_goes_over_the_pages_with_its_head_row() -> None:
    long = "긴 글 " * 40
    written = Written(doc(table([cell("번호", head=True), cell("이름", head=True), cell("설명", head=True)],
                                [cell("1"), cell("홍 길동", rows=2), cell(long)], [cell("1,200명"), cell(listed("bulletList", p("항목")))])))
    root = body_of({"1-2": written})
    made = next(t for t in root.iter(f"{P}tbl") if "번호" in cells(t).values())
    assert (made.get("pageBreak"), made.get("repeatHeader"), made.find(f"{P}pos").get("treatAsChar")) == ("CELL", "1", "0")
    assert cells(made) == {(0, 0): "번호", (0, 1): "이름", (0, 2): "설명", (1, 0): "1", (1, 1): "홍 길동", (1, 2): long,
                           (2, 0): "1,200명", (2, 2): "•항목"}
    assert [tc.get("header") for tc in made.iter(f"{P}tc")] == ["1"] * 3 + ["0"] * 5
    width = {int(tc.find(f"{P}cellAddr").get("colAddr")): int(tc.find(f"{P}cellSz").get("width")) for tc in made.iter(f"{P}tc")}
    page = root.find(f".//{P}pagePr")
    room = int(page.get("width")) - sum(int(page.find(f"{P}margin").get(side)) for side in ("left", "right"))
    assert sum(width.values()) == room == int(made.find(f"{P}sz").get("width")) and width[0] < width[2] / 5
    assert NUMBER.fullmatch("1,200명") and NUMBER.fullmatch("98.5%") and not NUMBER.fullmatch("홍 길동")


def test_pictures_are_in_the_package_once_and_fit_the_page() -> None:
    small, wide, gone = IMG, IMG.replace("0f8", "1f8"), IMG.replace("0f8", "2f8")
    pictures = {small: Picture("image/png", 300, 200, png(300, 200)), wide: Picture("image/jpeg", 1200, 300, b"jpg")}
    written = {"1-1": Written(doc(*({"type": "image", "attrs": {"id": i}} for i in (small, wide, gone)))),
               "3-3": Written(doc({"type": "image", "attrs": {"id": small}}))}
    made = package(new(qualitative=written, pictures=pictures))
    assert made.read("BinData/qualitative1.png") == png(300, 200) and made.read("BinData/qualitative2.jpg") == b"jpg"
    assert len([n for n in made.namelist() if "qualitative" in n]) == 2 and made.testzip() is None
    items = {e.get("id"): e.get("href") for e in etree.fromstring(made.read("Contents/content.hpf")).iter("{*}item")}
    drawn = [(items[e.find(f"{C}img").get("binaryItemIDRef")], int(e.find(f"{P}sz").get("width")), int(e.find(f"{P}sz").get("height")))
             for e in etree.fromstring(made.read(SECTION)).iter(f"{P}pic")]
    assert drawn == [("BinData/qualitative1.png", 22500, 15000), ("BinData/qualitative2.jpg", 42521, 10630),
                     ("BinData/qualitative1.png", 22500, 15000)]


def test_what_was_typed_is_only_text() -> None:
    typed = "${school} <hp:tbl> & \ud800끝"
    root = body_of({"1-2": Written(doc(p(typed), table([cell("${year}")])))})
    assert "${school} <hp:tbl> & 끝" in lines(root) and "${year}" in [t.get((0, 0)) for t in tables(root)]


def test_every_style_of_the_texts_is_in_the_form() -> None:
    written = Written(doc(p("글"), listed("orderedList", p("a")), table([cell("b", head=True)], [cell("c")])))
    made = package(new(qualitative=dict.fromkeys(CODES, written)))
    head, root = etree.fromstring(made.read("Contents/header.xml")), etree.fromstring(made.read(SECTION))
    for tag, attribute in (("paraPr", "paraPrIDRef"), ("charPr", "charPrIDRef"), ("borderFill", "borderFillIDRef"), ("tabPr", "tabPrIDRef")):
        ids = [e.get("id") for e in head.iter(H + tag)]
        assert len(set(ids)) == len(ids) == int(next(head.iter(H + tag)).getparent().get("itemCnt"))
        assert {e.get(attribute) for x in (root, head) for e in x.iter() if e.get(attribute)} - {NO_STYLE} <= set(ids)
    objects = [e.get("id") for tag in ("tbl", "pic") for e in root.iter(P + tag)]
    ours = [i for i in objects if int(i) > 1_900_000_000]
    assert len(set(ours)) == len(ours) == 6


def test_empty_lines_at_the_ends_are_left_out() -> None:
    t = table([cell("x")])
    assert blocks(Written(doc(p(), p("a"), p(), t, p(), p("b"), p(), p()))) == [p("a"), p(), t, p("b")]
