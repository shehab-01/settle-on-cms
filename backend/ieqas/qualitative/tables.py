"""별첨1 표 입력 (WO-33, 2-1): the numbers of the A-1, B-2 and B-3 sheets, typed once beside the 정성 text.

The same numbers go into the 재단's workbook (:func:`fill`) and into the tables of the report (:func:`printed`), so the two
always agree. Numbers are kept as they were typed (text without commas), so nothing is rounded on the way. The screen
counts and calculates the same way: ``frontend/src/lib/qual-tables.ts``.

The 30% 규정 of B-2 is not kept here: it is the one of 종합 판정 (:class:`Rule`).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from ieqas.domain import SchoolType
from ieqas.qualitative.doc import UNPRINTABLE
from ieqas.reports.content import replace_tokens

BUDGET = "1-1"
PROGRAMS = ("2-2", "2-3")
WITH_RULE = "2-2"
CODES = (BUDGET, *PROGRAMS)
ITEMS = ("인건비", "홍보비", "프로그램비")  # the form's own 비목; others come after them
NUMBERS = ("staff", "students", "office", "total")
STAFF_DECIMALS = 2  # FTE: 2.5일/주 = 0.5
MAX_DIGITS = 15  # what Excel keeps of a number
MAX_ROWS = 50
NAME_LIMIT = 200


class TableError(ValueError):
    """The numbers cannot be stored; the message is for the user."""


@dataclass(frozen=True)
class Rule:
    """단순 동영상 강의 수업 비율 제한 규정: 제정여부 (None: not answered) and 규정내용."""

    exists: bool | None = None
    text: str = ""


# ───────────── what is stored ─────────────


def _number(value, decimals: int = 0) -> str:
    text = re.sub(r"[,\s]", "", str(value if value is not None else ""))
    if text in ("", "."):
        return ""
    if not re.fullmatch(rf"\d{{0,{MAX_DIGITS}}}" + (rf"(\.\d{{0,{decimals}}})?" if decimals else ""), text):
        raise TableError(f"별첨1 표에는 숫자만 {MAX_DIGITS}자리까지 넣을 수 있습니다"
                         + (f"(소수점 아래 {decimals}자리까지)" if decimals else ""))
    whole, _, part = text.partition(".")
    return (whole.lstrip("0") or "0") + (f".{part}" if part else "")


def _name(value) -> str:
    text = " ".join(UNPRINTABLE.sub("", str(value or "")).split())
    if len(text) > NAME_LIMIT:
        raise TableError(f"별첨1 표의 이름은 {NAME_LIMIT}자까지 쓸 수 있습니다")
    return text


def _rows(value, of) -> list[dict]:
    rows = [of(r) for r in value if isinstance(r, dict)] if isinstance(value, list) else []
    if len(rows) > MAX_ROWS:
        raise TableError(f"별첨1 표의 행은 {MAX_ROWS}개까지 넣을 수 있습니다")
    return rows


def _at(value, i: int):
    return value[i] if isinstance(value, list) and i < len(value) else None


def _basis(raw: dict) -> str:
    return raw["basis"] if raw.get("basis") in ("1", "2") else ""


def whole(code: str, raw: dict | None) -> dict:
    """Every place of the table of ``code``, empty where nothing was typed; rows without anything in them are left out."""
    raw = raw if isinstance(raw, dict) else {}
    if code == BUDGET:
        items = _rows(raw.get("items"), lambda r: {"name": _name(r.get("name")), "planned": _number(r.get("planned")),
                                                   "spent": _number(r.get("spent"))})
        own = [{**(_at(items, i) or {"planned": "", "spent": ""}), "name": name} for i, name in enumerate(ITEMS)]
        return {"basis": _basis(raw), **{k: _number(raw.get(k), STAFF_DECIMALS * (k == "staff")) for k in NUMBERS},
                "items": own + [r for r in items[len(ITEMS):] if any(r.values())]}
    if code in PROGRAMS:
        terms = []
        for i in range(2):
            term = _at(raw.get("terms"), i)
            term = term if isinstance(term, dict) else {}
            rows = _rows(term.get("programs"), lambda r: {"name": _name(r.get("name")), "count": _number(r.get("count"))})
            terms.append({"students": _number(term.get("students")), "programs": [r for r in rows if any(r.values())]})
        return {"basis": _basis(raw), "enrolled": [_number(_at(raw.get("enrolled"), i)) for i in range(2)], "terms": terms}
    return {}


def _typed(value) -> bool:
    if isinstance(value, dict):
        return any(_typed(v) for v in value.values())
    return any(map(_typed, value)) if isinstance(value, list) else bool(value)


def has_content(code: str, form: dict | None) -> bool:
    """Something was typed (the names of the form's own 비목 are not)."""
    form = whole(code, form)
    return _typed({**form, "items": [{**r, "name": r["name"] if i >= len(ITEMS) else ""}
                                     for i, r in enumerate(form.get("items", ()))]})


def clean(code: str, raw: dict | None) -> dict:
    """To store: ``{}`` while there is nothing in it."""
    form = whole(code, raw)
    return form if has_content(code, form) else {}


def names_of(code: str, form: dict | None) -> dict:
    """For the year after: the names of the 비목 and the programs. Its numbers have to be typed."""
    form = whole(code, form)
    if code == BUDGET:
        return clean(code, {"items": [{"name": r["name"]} for r in form["items"]]})
    return clean(code, {"terms": [{"programs": [{"name": p["name"]} for p in t["programs"]]} for t in form.get("terms", ())]})


# ───────────── what is still missing ─────────────


def missing(code: str, form: dict | None, rule: Rule) -> int:
    """How many places that must be filled are empty (WO-33, 2-1, 완료 조건)."""
    form = whole(code, form)
    if code == BUDGET:
        return sum(not v for v in (form["basis"], *(form[k] for k in NUMBERS), *(v for r in form["items"] for v in r.values())))
    if code not in PROGRAMS:
        return 0
    chosen = form["enrolled"][int(form["basis"]) - 1] if form["basis"] else any(form["enrolled"])
    empty = (not form["basis"]) + (not chosen)
    for term in form["terms"]:
        empty += not term["students"]
        empty += sum(not v for p in term["programs"] or [{"name": "", "count": ""}] for v in p.values())
    if code == WITH_RULE:
        empty += rule.exists is None or (rule.exists and not rule.text.strip())
    return empty


# ───────────── the 자동계산 ─────────────


def percent(part: str, of: str, places: int = 2) -> Decimal | None:
    """``part`` ÷ ``of`` × 100, rounded as Excel's ROUND; None without both, or with 0 below."""
    if not part or not of or not Decimal(of):
        return None
    return (Decimal(part) * 100 / Decimal(of)).quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)


@dataclass(frozen=True)
class Subtotal:
    programs: int  # 프로그램 개수
    taking_part: str  # 참여학생수 합계; "" while there is none


def subtotal(term: dict) -> Subtotal:
    counts = [int(p["count"]) for p in term["programs"] if p["count"]]
    return Subtotal(sum(bool(p["name"]) for p in term["programs"]), str(sum(counts)) if counts else "")


# ───────────── the 재단's workbook ─────────────


@dataclass(frozen=True)
class Inserted:
    """``count`` rows before row ``at``, in the look of the row above it. ``columns``: only in these, None: in all.
    ``last``: that row is the last of its table, so the last new one takes its lower line."""

    sheet: str
    at: int
    count: int
    columns: str | None = None
    last: bool = False


@dataclass
class Fill:
    cells: dict = field(default_factory=dict)  # (sheet, cell) → value
    results: dict = field(default_factory=dict)  # of the form's own formulas
    formulas: dict = field(default_factory=dict)  # those that change with the number of rows
    amounts: set = field(default_factory=set)  # cells to show with commas: the form's would say 1.5E+11
    inserted: list[Inserted] = field(default_factory=list)  # from the top; the cells above are those after it


def _value(text: str) -> int | Decimal | None:
    return None if not text else Decimal(text) if "." in text else int(text)


def _share(part: str, of: str) -> Decimal | None:
    """The form's ``=E19/D15``, shown as a percentage by the cell."""
    return (Decimal(part) / Decimal(of)).quantize(Decimal(1).scaleb(-15)) if part and of and Decimal(of) else None


def fill(code: str, form: dict | None, rule: Rule, at: dict) -> Fill:
    """``at``: the places of the sheet (``form_cell_map_{year}.yaml``, tables)."""
    form, out, sheet = whole(code, form), Fill(), at["sheet"]

    def put(cell: str, value) -> None:
        if value is not None and value != "":
            out.cells[(sheet, cell)] = value

    def result(cell: str, value) -> None:
        if value is not None:
            out.results[(sheet, cell)] = value

    put(at["basis"], at["basis_options"].get(form["basis"]))
    if code == BUDGET:
        for name in NUMBERS:
            put(at[name], _value(form[name]))
        out.amounts |= {(sheet, at[name]) for name in ("office", "total")}
        result(at["staff_rate"], percent(form["staff"], form["students"]))
        result(at["office_rate"], percent(form["office"], form["total"]))
        c, items = at["items"], form["items"]
        if more := len(items) - (c["last"] - c["first"] + 1):
            out.inserted.append(Inserted(sheet, c["last"] + 1, more, "".join(c[k] for k in ("name", "planned", "spent", "rate")),
                                         last=True))
        for row, item in enumerate(items, c["first"]):
            planned, spent, rate = (f"{c[k]}{row}" for k in ("planned", "spent", "rate"))
            out.amounts |= {(sheet, planned), (sheet, spent)}
            put(planned, _value(item["planned"]))
            put(spent, _value(item["spent"]))
            result(rate, percent(item["spent"], item["planned"]))
            if row > c["last"]:
                put(f"{c['name']}{row}", item["name"])
                out.formulas[(sheet, rate)] = f"ROUND({spent}/{planned}*100,2)"
        return out

    for cell, number in zip(at["enrolled"], form["enrolled"], strict=True):
        put(cell, _value(number))
    if code == WITH_RULE:
        put(at["rule"]["exists"], {True: "Y", False: "N"}.get(rule.exists))
        put(at["rule"]["text"], rule.text.strip() if rule.exists else None)
    c, moved = at["columns"], 0
    for place, term in zip(at["terms"], form["terms"], strict=True):
        first, end = place["first"] + moved, place["last"] + moved + 1  # end: the row of 소계
        if (more := len(term["programs"]) - (end - first)) > 0:
            out.inserted.append(Inserted(sheet, end, more))
            end, moved = end + more, moved + more
            out.formulas[(sheet, f"{c['count']}{end}")] = "+".join(f"{c['count']}{r}" for r in range(first, end))
        put(f"{c['students']}{first}", _value(term["students"]))
        for row, program in enumerate(term["programs"], first):
            put(f"{c['name']}{row}", program["name"])
            put(f"{c['count']}{row}", _value(program["count"]))
        total = subtotal(term)
        if term["programs"]:
            put(f"{c['name']}{end}", replace_tokens(at["subtotal"], {"n": str(total.programs)}.__getitem__))
        result(f"{c['count']}{end}", _value(total.taking_part))
        result(f"{c['rate']}{end}", _share(total.taking_part, term["students"]))
    return out


# ───────────── the report ─────────────


def _cell(*lines: str, head: bool = False, cols: int = 1, rows: int = 1) -> dict:
    return {"type": "tableHeader" if head else "tableCell", "attrs": {"colspan": cols, "rowspan": rows},
            "content": [{"type": "paragraph", **({"content": [{"type": "text", "text": t}]} if t else {})} for t in lines]}


def _table(rows: Iterable[list[dict]]) -> dict:
    return {"type": "table", "content": [{"type": "tableRow", "content": r} for r in rows]}


def _shown(number: str) -> str:
    return f"{Decimal(number):,}" if number else ""


def _rate(part: str, of: str, places: int = 2) -> str:
    return "" if (rate := percent(part, of, places)) is None else f"{rate}"


def _budget_tables(form: dict, year: int) -> dict[str, list[dict]]:
    out = {}
    if form["staff"] or form["students"]:
        basis = {"1": f"※ {year}.4.1. 기준", "2": f"※ {year - 1}.10.1. 기준"}.get(form["basis"])
        out["학위과정 투입 국제전담인력 비율"] = [
            _table([[_cell(*t, head=True) for t in (("학위과정 투입", "국제전담인력"), ("전체 외국인 유학생 수",),
                                                    ("학위과정 투입", "국제전담인력 비율(%)"))],
                    [_cell(t) for t in (_shown(form["staff"]), _shown(form["students"]),
                                        _rate(form["staff"], form["students"]))]]),
            *([{"type": "paragraph", "content": [{"type": "text", "text": basis}]}] if basis else [])]
    if form["office"] or form["total"]:
        out["국제업무담당조직 예산 비율"] = [
            _table([[_cell(t, head=True) for t in ("국제업무담당조직 예산", "전체 대학예산", "국제처 예산 비율(%)")],
                    [_cell(t) for t in (_shown(form["office"]), _shown(form["total"]), _rate(form["office"], form["total"]))]])]
    if any(r["planned"] or r["spent"] for r in form["items"]):
        rows = [[_cell(t, head=True) for t in ("비목", "국제처 총예산액", "집행액", "집행률", "산출내역")]]
        for r in form["items"]:
            rate = _rate(r["spent"], r["planned"])
            rows.append([_cell(t) for t in (r["name"], _shown(r["planned"]), _shown(r["spent"]), rate and f"{rate}%", "")])
        out["국제업무담당조직 예산투입 현황"] = [_table(rows)]
    return out


def _program_table(form: dict, year: int, title: str, name: str) -> dict[str, list[dict]]:
    if not _typed(form["terms"]):
        return {}
    rows = [[_cell(*t, head=True) for t in (("학년도",), (name,), ("주요 내용",), ("유학생 수", "(명)"), ("참여 학생수", "(명)"),
                                            ("재학생 대비", "참여 학생 비율(%)"))]]
    for label, term in zip((f"{year - 1}.2학기", f"{year}.1학기"), form["terms"], strict=True):
        programs, total = term["programs"] or [{"name": "", "count": ""}], subtotal(term)
        for i, p in enumerate(programs):
            row = [_cell(p["name"]), _cell(""), _cell(_shown(p["count"])), _cell("")]
            if i == 0:
                row.insert(0, _cell(label, rows=len(programs) + 1))
                row.insert(3, _cell(_shown(term["students"]), rows=len(programs) + 1))
            rows.append(row)
        rows.append([_cell(f"소 계( {total.programs or ''} )개", cols=2), _cell(_shown(total.taking_part)),
                     _cell(_rate(total.taking_part, term["students"], 1))])  # 작성방법 4): 소수점 첫째자리까지
    return {title: [_table(rows)]}


def printed(code: str, form: dict | None, year: int, school_type: str) -> dict[str, list[dict]]:
    """The tables 서식1 has for these numbers, by its small heading: blocks as those of a text. Only what was typed.
    산출내역 and 주요 내용 are not asked for on the screen, so they stay empty."""
    form = whole(code, form)
    if code == BUDGET:
        return _budget_tables(form, year)
    if code not in PROGRAMS:
        return {}
    kind = ("생활 및 진로 지원" if code != WITH_RULE else
            "학업지원 및 산학협력" if school_type == SchoolType.COLLEGE else "학업지원")
    return _program_table(form, year, f"유학생 {kind} 프로그램 운영 현황", f"유학생 {kind} 프로그램")
