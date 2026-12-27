"""Is each column of a file connected to the right item (WO-H9), and is the file of the chosen form (WO-H10)?

A column is connected by itself only when its name equals the item's name or a synonym (``reader.map_headers``).
This module looks at the result, whoever made it: a required item without a column, a column whose values do not
look like the item (a 급수 where the test's name belongs), one column feeding two items, and what to recommend for an
item that has no column or a doubtful one. Nothing here changes the mapping or blocks the upload.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from ieqas.uploads import values as V
from ieqas.uploads.forms import Column, FormSpec
from ieqas.uploads.reader import (
    HEADER_JOIN,
    UploadError,
    _blank,
    _required,
    cell_text,
    lacks_terms,
    locate_in,
    normalize_header,
)

SAMPLED = 200  # values looked at per column
SHOWN = 2  # values quoted in a message
OK, NONE, MISSING, DOUBT, SHARED, RECOMMENDED = "ok", "none", "missing", "doubt", "shared", "recommended"
CHECK = (MISSING, DOUBT, SHARED, RECOMMENDED)  # the states "확인 필요 N" counts
TEXT_CHECK = "연결이 맞는지 확인하세요"

_GRADE = re.compile(r"\d\s*급|\d\s*단계|^\d$|^[ABC][12]$", re.IGNORECASE)
_NUMBERS = (V.to_int, V.to_decimal, V.to_percent, V.to_minutes, V.to_gpa)


def _test(value) -> None:
    if V.parse_test(value) is None:
        raise ValueError


def _grade(value) -> None:
    if not _GRADE.search(str(value).strip()):
        raise ValueError


# column key → (what its values are, with the particle for "…이/가 아닙니다", check: raises when it is not one). These also find a column by value.
BY_VALUE = {"test": ("시험 이름이", _test), "grade": ("급수가", _grade)}


def _kind(column: Column) -> tuple[str, object] | None:
    """What the column's values should be; None for free text, where any value fits."""
    if column.key in BY_VALUE:
        return BY_VALUE[column.key]
    if column.parse is V.text:
        return None
    name = "날짜가" if column.parse is V.to_date else "숫자가" if column.parse in _NUMBERS else f"{column.header}에 맞는 값이"
    return name, column.parse


def _fits(check, value) -> bool:
    try:
        check(value)
    except ValueError:
        return False
    return True


def _values(body: list[list], idx: int) -> list:
    out = []
    for row in body:
        if idx < len(row) and not _blank(row[idx]):
            out.append(row[idx])
            if len(out) == SAMPLED:
                break
    return out


def _mostly(check, values: list) -> bool:
    return bool(values) and 2 * sum(1 for v in values if _fits(check, v)) >= len(values)


def _doubt(column: Column, body: list[list], idx: int) -> str | None:
    kind = _kind(column)
    values = _values(body, idx) if kind else []
    if not values or _mostly(kind[1], values):
        return None
    wrong = list(dict.fromkeys(cell_text(v) for v in values if not _fits(kind[1], v)))
    more = " …" if len(wrong) > SHOWN else ""
    return f"{TEXT_CHECK}. 이 열의 값({', '.join(wrong[:SHOWN])}{more})은 {kind[0]} 아닙니다"


def _names(column: Column) -> list[str]:
    return [normalize_header(a) for a in (column.aliases or (column.header,))]


def _by_name(column: Column, headers: list, free: Iterable[int]) -> tuple[int, bool] | None:
    """The free column whose name only contains the item's (or the other way round), and whether it begins with it."""
    best = None
    for idx in free:
        cell = headers[idx]
        if not isinstance(cell, str) or not cell.strip():
            continue
        group = normalize_header(cell.split(HEADER_JOIN)[0]) if HEADER_JOIN in cell else ""
        h = normalize_header(cell.replace(HEADER_JOIN, " "))
        for a in _names(column):
            if len(a) < max(2, len(group) + 1) or len(h) < 2:  # the group title alone does not say what a column holds
                continue
            begins = h.startswith(a)
            if begins or a in h or h in a:
                score = (begins, min(len(a), len(h)))
                if best is None or score > best[0]:
                    best = (score, idx)
    return None if best is None else (best[1], best[0][0])


@dataclass(frozen=True)
class Link:
    """One item of the form: its state, what to tell the user and the file column to recommend."""

    state: str
    message: str = ""
    suggest: int | None = None


def review(spec: FormSpec, headers: list, body: list[list], mapping: dict[str, int],
           terms: dict[str, str] | None = None) -> dict[str, Link]:
    used: dict[int, list[str]] = {}
    for key, idx in mapping.items():
        used.setdefault(idx, []).append(key)
    doubts = {c.key: text for c in spec.columns if c.key in mapping
              and (text := _doubt(c, body, mapping[c.key])) is not None}
    # a column held only by a doubtful item can be recommended for another
    free = [i for i in range(len(headers)) if all(k in doubts for k in used.get(i, []))]
    with_terms = {**mapping, "semester": -1} if terms and lacks_terms(spec, mapping) else mapping
    missing = set(_required(spec, with_terms))
    wide = any(c.wide_of and c.key in mapping for c in spec.columns)
    out = {}
    for c in spec.columns:
        idx = mapping.get(c.key)
        others = [k for k in used.get(idx, []) if k != c.key] if idx is not None else []
        if others:
            labels = ", ".join(spec.column(k).header for k in others)
            out[c.key] = Link(SHARED, f"{TEXT_CHECK}. 같은 열이 {labels} 항목에도 연결되어 있습니다")
            continue
        if idx is not None and c.key not in doubts:
            out[c.key] = Link(OK)
            continue
        if idx is None and not c.in_template and not (c.wide_of and wide):
            out[c.key] = Link(NONE)  # an old or To 학기 column the file does not have
            continue
        by_value = next((i for i in free if i != idx and _mostly(BY_VALUE[c.key][1], _values(body, i))),
                        None) if c.key in BY_VALUE else None
        named = _by_name(c, headers, (i for i in free if i != idx))
        suggest = by_value if by_value is not None else named[0] if named else None
        if c.key in doubts:
            out[c.key] = Link(DOUBT, doubts[c.key], suggest)
        elif c.header in missing:
            out[c.key] = Link(MISSING, "필수 항목인데 연결된 열이 없습니다", suggest)
        else:
            out[c.key] = Link(RECOMMENDED if named and named[1] else NONE, "", suggest)
    return out


def to_check(links: dict[str, Link]) -> int:
    """The N of "확인 필요 N"."""
    return sum(1 for link in links.values() if link.state in CHECK)


# ───────────── the wrong form (WO-H10) ─────────────


@dataclass(frozen=True)
class FormFit:
    code: str
    matched: int  # columns of the file that are items of the form
    columns: int  # columns of the file with a name
    complete: bool  # every required item has a column


def fit(tables: list[tuple[str, list[list]]], spec: FormSpec) -> FormFit:
    try:
        found = locate_in(tables, spec)
    except UploadError:
        return FormFit(spec.code, 0, 0, False)
    mapping = {**found.mapping, "semester": -1} if lacks_terms(spec, found.mapping) else found.mapping
    return FormFit(spec.code, len(found.mapping), sum(1 for h in found.headers if not _blank(h)),
                   not _required(spec, mapping))


CLEARLY_BETTER = 3  # columns more than the chosen form, when that one is complete too


def better_form(tables: list[tuple[str, list[list]]], chosen: FormSpec,
                specs: Iterable[FormSpec]) -> tuple[FormFit, FormFit] | None:
    """(the form the file looks like, the chosen one), when another form suits the file's column names better."""
    now = fit(tables, chosen)
    others = [f for s in specs if s.code != chosen.code and (f := fit(tables, s)).complete]
    best = max(others, key=lambda f: f.matched, default=None)
    if best is None or best.matched < now.matched + (CLEARLY_BETTER if now.complete else 1):
        return None
    return best, now
