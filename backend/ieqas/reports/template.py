"""The report's settings files, and their paragraphs and tables with every style worked out.

:func:`paragraph` and :func:`table` give plain dicts in Word's own units (DXA, half-points), ready to be written:

    paragraph  {kind: "p", text, page_break, tab, align, before, after, line, left, right, hanging, firstLine, font: {...}}
    font       {name, size, color, scale, tracking, bold}
    table      {kind: "t", align, grid: [width], rows: [{height, cells: [{span, merge, fill, valign, lines, margins, paras}]}]}
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Callable

import yaml

DIR = Path(__file__).parent
SIDES = ("top", "left", "bottom", "right")
INDENTS = ("before", "after", "left", "right", "hanging", "firstLine")
FONT_KEYS = ("font", "size", "color", "scale", "tracking", "bold")
TOKEN = re.compile(r"\$\{([^}]+)\}")

Fill = Callable[[str], str]


@lru_cache(maxsize=None)
def load(name: str) -> dict:
    """format, cover, monitoring or survey. Read only: the caller must not change it."""
    return yaml.safe_load((DIR / f"{name}.yaml").read_text(encoding="utf-8"))


def replace_tokens(text: str, value_of: Fill) -> str:
    return TOKEN.sub(lambda m: value_of(m.group(1)), text)


def _dxa(size: float, percent: float) -> int:
    """``percent`` of a size in pt as 1/20 pt, rounded half away from zero."""
    v = size * 20 * percent / 100
    return int(abs(v) + 0.5) * (1 if v >= 0 else -1)


def _font(style: dict, fmt: dict) -> dict:
    size = style["size"]
    out = {"name": fmt["fonts"][style["font"]], "size": int(size * 2), "color": style.get("color"),
           "scale": style.get("scale"), "tracking": _dxa(size, style.get("tracking", 0)) or None,
           "bold": style.get("bold")}
    return {k: v for k, v in out.items() if v is not None}


def paragraph(block: dict, text: str = "") -> dict:
    fmt = load("format")
    if "style" not in block:  # an empty line of a given height, or an unformatted one
        out = {"kind": "p", "text": "", "font": _font(fmt["default"], fmt)}
        out |= {"line": block["gap"]} if "gap" in block else {}
        return out | ({"page_break": True} if block.get("page_break") else {})
    style = {**fmt["styles"][block["style"]], **{k: v for k, v in block.items() if k != "style"}}
    out = {"kind": "p", "text": text, "font": _font(style, fmt), "align": style.get("align"), "tab": style.get("dots"),
           "line": _dxa(style["size"], style["line"]) if "line" in style else None,
           "page_break": style.get("page_break"), **{k: style.get(k) for k in INDENTS}}
    return {k: v for k, v in out.items() if v or k in ("text", "kind")}


def cell(block: dict, text: str = "") -> dict:
    """A table cell: each line of ``text`` is a paragraph of its own, as in the originals."""
    fmt = load("format")
    look = {k: v for k, v in block.items() if k in ("style", "line", "align", *FONT_KEYS)}
    lines = str(block.get("lines", "")).split()
    if len(lines) == 1:
        lines *= 4
    down = block.get("merge") == "down"
    return {
        "span": block.get("span", 1), "merge": block.get("merge"),
        "fill": fmt["fills"][block["fill"]] if "fill" in block else None,
        "valign": None if down else block.get("valign", "center"),
        "lines": dict(zip(SIDES, (fmt["lines"][name] for name in lines), strict=True)) if lines else {},
        "margins": {} if down else dict(zip(SIDES, fmt["margins"][block.get("margins", "cell")], strict=True)),
        "paras": [paragraph(look, part) for part in text.split("\n")],
    }


def table(block: dict, rows: list[dict]) -> dict:
    """``rows``: {height, cells} with the cells already made by :func:`cell`."""
    return {"kind": "t", "align": block["table"].get("align"), "grid": block["table"]["grid"], "rows": rows}
