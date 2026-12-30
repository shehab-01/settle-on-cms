"""The text of a 정성 지표: a tree of a few kinds of nodes, as the editor (Tiptap) gives it.

:func:`clean` builds a new tree of what is allowed (문단, 목록, 굵게, 표, 그림) and nothing else, so what a paste or a
hand-made request brings along is never stored (WO-33, 3). The report is made from the same tree.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

EMPTY = {"type": "doc", "content": []}
MAX_NODES = 20_000
MAX_CHARS = 200_000
MAX_DEPTH = 24  # of lists in lists and in cells
MAX_SPAN = 100
LISTS = ("bulletList", "orderedList")
CELLS = ("tableCell", "tableHeader")
UNPRINTABLE = re.compile("[^\t\n\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
IMAGE_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


class DocError(ValueError):
    """The text cannot be stored; the message is for the user."""


class _Cleaner:
    def __init__(self) -> None:
        self.nodes = self.chars = 0

    def children(self, node: dict, depth: int) -> list[dict]:
        found = node.get("content")
        if depth > MAX_DEPTH:
            raise DocError("목록이 너무 깊습니다. 들여쓰기를 줄여 주세요")
        kept = [c for c in found if isinstance(c, dict)] if isinstance(found, list) else []
        self.nodes += len(kept)
        if self.nodes > MAX_NODES:
            raise DocError("내용이 너무 많습니다. 표를 줄이거나 나누어 주세요")
        return kept

    def inline(self, node: dict, depth: int) -> list[dict]:
        out = []
        for c in self.children(node, depth):
            if c.get("type") == "hardBreak":
                out.append({"type": "hardBreak"})
            elif c.get("type") == "text" and isinstance(c.get("text"), str) and (text := UNPRINTABLE.sub("", c["text"])):
                self.chars += len(text)
                if self.chars > MAX_CHARS:
                    raise DocError(f"{MAX_CHARS:,}자까지 쓸 수 있습니다")
                marks = c.get("marks")
                bold = isinstance(marks, list) and any(isinstance(m, dict) and m.get("type") == "bold" for m in marks)
                out.append({"type": "text", "text": text, **({"marks": [{"type": "bold"}]} if bold else {})})
        return out

    def blocks(self, node: dict, depth: int, *, in_cell: bool = False) -> list[dict]:
        out = []
        for c in self.children(node, depth):
            kind = c.get("type")
            if kind == "paragraph":
                out.append(_node("paragraph", self.inline(c, depth + 1)))
            elif kind in LISTS:
                items = [i for i in (self.item(x, depth + 1, in_cell) for x in self.children(c, depth + 1)
                                     if x.get("type") == "listItem") if i]
                if items:
                    out.append(_node(kind, items))
            elif kind == "table" and not in_cell:
                if table := self.table(c, depth + 1):
                    out.append(table)
            elif kind == "image" and not in_cell:
                attrs = c.get("attrs")
                image = attrs.get("id") if isinstance(attrs, dict) else None
                if isinstance(image, str) and IMAGE_ID.fullmatch(image):
                    out.append({"type": "image", "attrs": {"id": image}})
        return out

    def item(self, node: dict, depth: int, in_cell: bool) -> dict | None:
        """A list item begins with a paragraph; no table or picture in it."""
        inside = [b for b in self.blocks(node, depth, in_cell=True) if b["type"] == "paragraph" or b["type"] in LISTS]
        if not inside:
            return None
        if inside[0]["type"] != "paragraph":
            inside.insert(0, _node("paragraph", []))
        return _node("listItem", inside)

    def table(self, node: dict, depth: int) -> dict | None:
        rows = []
        for r in self.children(node, depth):
            if r.get("type") != "tableRow":
                continue
            cells = []
            for c in self.children(r, depth + 1):
                if c.get("type") in CELLS:
                    inside = self.blocks(c, depth + 2, in_cell=True) or [_node("paragraph", [])]
                    attrs = c.get("attrs") if isinstance(c.get("attrs"), dict) else {}
                    cells.append({"type": c["type"], "attrs": {k: _span(attrs.get(k)) for k in ("colspan", "rowspan")},
                                  "content": inside})
            rows.append(_node("tableRow", cells))
        return _node("table", rows) if any(r.get("content") for r in rows) else None


def _node(kind: str, content: list[dict]) -> dict:
    return {"type": kind, "content": content} if content else {"type": kind}


def _span(value) -> int:
    return value if type(value) is int and 1 <= value <= MAX_SPAN else 1


def clean(raw) -> dict:
    if not isinstance(raw, dict) or raw.get("type") != "doc":
        raise DocError("내용의 형식이 올바르지 않습니다")
    return {"type": "doc", "content": _Cleaner().blocks(raw, 0)}


def nodes(node: dict) -> Iterator[dict]:
    for c in node.get("content", ()):
        yield c
        yield from nodes(c)


def image_ids(doc: dict) -> list[str]:
    return [n["attrs"]["id"] for n in nodes(doc) if n["type"] == "image"]


def has_content(doc: dict) -> bool:
    """A letter, a table or a picture."""
    return any(n["type"] in ("table", "image") or (n["type"] == "text" and n["text"].strip()) for n in nodes(doc))


def replace_images(doc: dict, new_ids: dict[str, str]) -> dict:
    """The same text with other pictures; one without a new id is left out."""
    def copy(node: dict) -> dict:
        if node["type"] == "image":
            return {"type": "image", "attrs": {"id": new_ids[node["attrs"]["id"]]}}
        if "content" not in node:
            return node
        return {**node, "content": [copy(c) for c in node["content"]
                                    if c["type"] != "image" or c["attrs"]["id"] in new_ids]}
    return copy(doc)
