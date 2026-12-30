"""정성 실적 자료 (WO-33): the six 지표, what a text may hold, the states and the names of the 별첨2."""

from __future__ import annotations

import json
import struct
import zlib

import pytest

from ieqas.domain import SchoolType
from ieqas.qualitative import CODES, Proof, State, bundle, indicators, state_of
from ieqas.qualitative import doc as docs
from ieqas.qualitative import images

IMG = "0f8fad5b-d9cb-469f-a165-70867728950e"


def p(*texts, **marks) -> dict:
    return {"type": "paragraph", "content": [{"type": "text", "text": t} for t in texts]} if texts else {"type": "paragraph"}


def doc(*blocks) -> dict:
    return {"type": "doc", "content": list(blocks)}


def png(width=3, height=2) -> bytes:
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + b"\x20\x40\x60" * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def jpeg(width=30, height=20) -> bytes:
    return (b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"JFIF\0" + bytes(9)
            + b"\xff\xc0" + struct.pack(">HBHH", 11, 8, height, width) + bytes(4) + b"\xff\xd9")


def test_the_six_indicators_follow_the_school_and_the_year() -> None:
    six = indicators(SchoolType.UNIV4, 2026)
    assert [i["code"] for i in six] == list(CODES) == ["1-1", "1-2", "2-2", "2-3", "3-2", "3-3"]
    assert [i["no"] for i in six] == ["Ⅰ-1", "Ⅰ-2", "Ⅱ-2", "Ⅱ-3", "Ⅲ-2", "Ⅲ-3"]
    college = indicators(SchoolType.COLLEGE, 2026)
    assert [i["code"] for i, j in zip(six, college, strict=True) if i["name"] != j["name"]] == ["2-2"]
    for school in SchoolType:
        text = json.dumps(indicators(school, 2027), ensure_ascii=False)
        assert "${" not in text and "2027" in text and all(i["sections"] for i in indicators(school, 2027))


def test_a_text_keeps_only_what_the_editor_has() -> None:
    dirty = doc(
        {"type": "paragraph", "attrs": {"style": "color:red", "onclick": "x"}, "content": [
            {"type": "text", "text": "a\x00b\x0b", "marks": [{"type": "bold", "attrs": {"x": 1}}, {"type": "link"}]},
            {"type": "hardBreak", "x": 1}, {"type": "text", "text": ""}, {"type": "mention", "attrs": {}}, "junk"]},
        {"type": "heading", "content": [{"type": "text", "text": "gone"}]},
        {"type": "script"}, {"type": "image", "attrs": {"id": IMG, "src": "https://bad"}},
        {"type": "image", "attrs": {"id": "../x"}}, {"type": "image"},
        {"type": "bulletList", "content": [{"type": "listItem", "content": [
            {"type": "orderedList", "content": [{"type": "listItem", "content": [p("in")]}]}]},
            {"type": "paragraph"}, {"type": "listItem"}]},
        {"type": "bulletList"},
    )
    assert docs.clean(dirty) == doc(
        {"type": "paragraph", "content": [{"type": "text", "text": "ab", "marks": [{"type": "bold"}]}, {"type": "hardBreak"}]},
        {"type": "image", "attrs": {"id": IMG}},
        {"type": "bulletList", "content": [{"type": "listItem", "content": [
            p(), {"type": "orderedList", "content": [{"type": "listItem", "content": [p("in")]}]}]}]},
    )


def test_tables_keep_their_spans_and_have_no_table_or_picture_inside() -> None:
    def cell(*blocks, kind="tableCell", **attrs):
        return {"type": kind, "attrs": attrs, "content": list(blocks)}
    inner = {"type": "table", "content": [{"type": "tableRow", "content": [cell(p("x"))]}]}
    [table] = docs.clean(doc({"type": "table", "content": [
        {"type": "tableRow", "content": [cell(p("머리"), kind="tableHeader", colspan=2, rowspan="3", colwidth=[9])]},
        {"type": "tableRow", "content": [cell(inner, p("a")), cell({"type": "image", "attrs": {"id": IMG}}, colspan=9999)]},
        {"type": "tableRow"},
    ]}))["content"]
    assert table["content"] == [
        {"type": "tableRow", "content": [{"type": "tableHeader", "attrs": {"colspan": 2, "rowspan": 1}, "content": [p("머리")]}]},
        {"type": "tableRow", "content": [
            {"type": "tableCell", "attrs": {"colspan": 1, "rowspan": 1}, "content": [p("a")]},
            {"type": "tableCell", "attrs": {"colspan": 1, "rowspan": 1}, "content": [p()]}]},
        {"type": "tableRow"},  # every cell of it is covered by the rows above
    ]
    assert docs.clean(doc({"type": "table", "content": [{"type": "tableRow"}]})) == docs.EMPTY


def test_a_text_that_cannot_be_stored_is_refused() -> None:
    deep = p("x")
    for _ in range(40):
        deep = {"type": "bulletList", "content": [{"type": "listItem", "content": [p("a"), deep]}]}
    for bad in (None, [], {"type": "paragraph"}, doc(deep), doc(p("가" * (docs.MAX_CHARS + 1))),
                doc(*[p()] * (docs.MAX_NODES + 1))):
        with pytest.raises(docs.DocError):
            docs.clean(bad)
    assert docs.clean({"type": "doc", "content": "x"}) == docs.EMPTY


def test_what_counts_as_written() -> None:
    table = {"type": "table", "content": [{"type": "tableRow", "content": [{"type": "tableCell", "content": [p()]}]}]}
    image = {"type": "image", "attrs": {"id": IMG}}
    assert not any(docs.has_content(docs.clean(d)) for d in (docs.EMPTY, doc(p()), doc(p(" ", "\n"))))
    assert all(docs.has_content(docs.clean(d)) for d in (doc(p("a")), doc(table), doc(p(), image)))
    assert docs.replace_images(doc(p("a"), image, table), {}) == doc(p("a"), table)
    assert docs.image_ids(docs.replace_images(doc(image), {IMG: "new"})) == ["new"]


@pytest.mark.parametrize("given,state", [
    ({}, State.NONE), ({"files": 1}, State.WRITING), ({"has_content": True}, State.WRITING),
    ({"has_content": True, "done": True}, State.DONE), ({"done": True}, State.NONE),
    ({"not_applicable": True, "done": True}, State.WRITING), ({"not_applicable": True, "reason": " ", "done": True}, State.WRITING),
    ({"not_applicable": True, "reason": "없음"}, State.WRITING),
    ({"not_applicable": True, "reason": "없음", "done": True}, State.NOT_APPLICABLE),
])
def test_states(given, state) -> None:
    assert state_of(**{"not_applicable": False, "reason": "", "done": False, "has_content": False, "files": 0, **given}) == state


def test_the_annex_is_numbered_over_its_folders() -> None:
    proofs = [Proof("1", "3-3", "만족도.pdf", 12), Proof("2", "1-1", "예산/표.xlsx", None), Proof("3", "1-1", "계획.pdf", 3)]
    folders = bundle(indicators(SchoolType.UNIV4, 2026), proofs, "한국대학교")
    assert [f.name.split("_")[0] for f in folders] == ["Ⅰ-1", "Ⅰ-2", "Ⅱ-2", "Ⅱ-3", "Ⅲ-2", "Ⅲ-3"]
    assert all(c not in f.name for f in folders for c in " ()/·,")
    names = [name for f in folders for name, _ in f.files]
    assert [n[:3] for n in names] == ["001", "002", "003"] and names[0].startswith("001_한국대학교_예산")
    assert "/" not in names[0] and names[2].endswith("만족도.pdf")


def test_a_picture_is_known_by_its_bytes() -> None:
    assert images.read(png(3, 2)) == ("image/png", 3, 2)
    assert images.read(jpeg(30, 20)) == ("image/jpeg", 30, 20)
    for bad in (b"", b"GIF89a" + bytes(40), b"<svg onload=x>", png()[:20], jpeg()[:10], b"\xff\xd8\xff\xe0\x00\x00" * 5,
                png(20_000, 1)[:40]):
        assert images.read(bad) is None
