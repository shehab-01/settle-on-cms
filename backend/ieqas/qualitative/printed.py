"""What the 신규인증 report says at the place of a 정성 지표 (WO-33, 6)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ieqas.qualitative.doc import EMPTY, has_content
from ieqas.reports.content import settings


@dataclass(frozen=True)
class Written:
    doc: dict
    not_applicable: bool = False
    reason: str = ""
    tables: dict[str, list[dict]] = field(default_factory=dict)  # 별첨1 표 입력: heading of the form → blocks


@dataclass(frozen=True)
class Picture:
    content_type: str
    width: int  # pixels
    height: int
    content: bytes


NOTHING = Written(EMPTY)


def _paragraph(text: str) -> dict:
    return {"type": "paragraph", "content": [{"type": "text", "text": text}]}


def _blank(block: dict) -> bool:
    return block["type"] == "paragraph" and not has_content(block)


def is_missing(written: Written) -> bool:
    """Nothing to print: the report says so at this place, and is not 제출용."""
    return not (written.reason.strip() if written.not_applicable else has_content(written.doc))


def blocks(written: Written) -> list[dict]:
    """The text; for 해당없음 the 편람's phrase and the 사유; without either, that it is missing. No empty paragraphs at
    the ends, or after a table, which keeps a line of its own."""
    words = settings()["qualitative"]
    if is_missing(written):
        return [_paragraph(words["missing"])]
    if written.not_applicable:
        first, *more = written.reason.strip().splitlines()
        return [_paragraph(words["not_applicable"]), *map(_paragraph, [words["reason"] + first, *filter(str.strip, more)])]
    out: list[dict] = []
    for b in written.doc["content"]:
        if not (_blank(b) and (not out or out[-1]["type"] == "table")):
            out.append(b)
    while _blank(out[-1]):
        out.pop()
    return out


def text_of(block: dict) -> str:
    return block.get("text", "") + "".join(map(text_of, block.get("content", ())))


def same(text: str) -> str:
    """A heading without its number, mark, spaces and what is in brackets."""
    text = re.sub(r"^\W*(\d+|[가-하])[.)]|^<표>", "", text.strip())
    return re.sub(r"\([^)]*\)|※.*|\W", "", text)


def headings(indicator: dict) -> dict[str, str]:
    """The form's own small headings of the 지표 (``ieqas.qualitative.indicators``), by :func:`same`: a line the staff
    typed with the same words is printed as the form has it."""
    out = {}
    for s in indicator["sections"]:
        out[same(s["title"])] = f"∙ {s['title']}"
        for title in s["tables"]:
            out.setdefault(same(title), f"  - {title}")
    return out
