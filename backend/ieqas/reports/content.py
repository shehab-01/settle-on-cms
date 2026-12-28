"""What a report says: the values of the indicator screens, the rules' texts and the 소명 sentences, put into the
track's template (WO-24~28).

A cell without a value is empty: not applicable, or not entered yet. 0 is "0". "-" is only for a ratio that cannot be
calculated because its denominator is 0 (WO-26).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from ieqas.calc.language import CLAIM_COUNTED, CLAIM_EXCLUDED_NEW
from ieqas.calc.types import IndicatorValue
from ieqas.core.decimal_utils import format_decimal
from ieqas.domain import CLAIM_CODES, Indicator, ResultStatus, SchoolType
from ieqas.reports import template
from ieqas.rules.engine import COMPARATOR_TEXT, RuleNotFound, RuleSet
from ieqas.rules.loader import TRACK_KO, load_seed_rules, seed_years

TRACKS = ("monitoring", "survey")  # 신규인증 waits for its form
INPUTS = {"survey": ("video30_rule",)}  # the cells the staff write themselves (WO-28)
LANGUAGE = (Indicator.LANG_NEW, Indicator.LANG_ENROLLED)
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"
ROSTER_NOTE = "(명단은 엑셀 비고란 '소명자' 참조)"
FILE_NAME_LIMIT = 60  # of the school's name


@dataclass(frozen=True)
class ReportData:
    track: str
    year: int
    school: str
    campus: str  # main | branch
    rules: RuleSet  # of the track
    outcomes: dict  # Calculation.outcomes
    inputs: dict[str, str] = field(default_factory=dict)
    draft: bool = False
    cover: bool = True  # 표지·목차 포함


# ───────────── the values ─────────────


def shown_values(value: IndicatorValue) -> dict[str, str]:
    """The cells and the ratio of one stage as the report writes them; {} when the indicator does not apply or has
    no input."""
    cells = value.cells
    nobody = value.indicator in LANGUAGE and not any(cells.values())  # 신입(재학)이 없는 학교
    if value.status == ResultStatus.EXCLUDED or nobody or (value.status == ResultStatus.MISSING_INPUT
                                                           and value.ratio is None):
        return {}
    out = {k: f"{n:,}" for k, n in cells.items() if n is not None}
    if value.ratio is not None:
        out["ratio"] = f"{value.ratio:.2f}"
    elif value.status == ResultStatus.NOT_COMPUTABLE:
        out["ratio"] = "-"
    return out


def _letter(n: int) -> str:
    """0 → A … 25 → Z, 26 → AA."""
    return (_letter(n // 26 - 1) if n >= 26 else "") + chr(ord("A") + n % 26)


@dataclass
class _LawTable:
    """The 법령교육 table: a row per 교육프로그램, each student counted once (in the first program), 소명 전."""

    pattern: dict
    rows: list[dict[str, str]]
    values: dict[str, str]

    def _with(self, key: str, number: str, **letters) -> str:
        """``120 (B)``; only the letter, as the sample prints it, while there is no number."""
        text = template.replace_tokens(self.pattern[key], {"number": number, **letters}.__getitem__)
        return text if number else text.strip().removeprefix("(").removesuffix(")") if "\n" not in text else text.strip()

    def row(self, i: int) -> dict[str, str]:
        row = self.rows[i] if i < len(self.rows) else {}
        return {"program.name": row.get("name", ""), "program.topic": row.get("topic", ""),
                "program.count": self._with("count", row.get("count", ""), letter=_letter(1 + i))}

    def totals(self, length: int) -> dict[str, str]:
        sub = _letter(1 + length)
        return {"law.enrolled": self._with("enrolled", self.values.get("enrolled", "")),
                "law.subtotal": self._with("subtotal", self.values.get("participants", ""), letter=sub,
                                           sum="+".join(_letter(1 + i) for i in range(length))),
                "law.rate": self._with("rate", self.values.get("ratio", ""), letter=_letter(2 + length), sub=sub)}


def _law_table(outcome, pattern: dict) -> _LawTable:
    values = shown_values(outcome.before) if outcome else {}
    rows = [{"name": p.name, "topic": p.topic or "", "count": f"{p.count_before:,}" if values else ""}
            for p in outcome.programs if p.qualifies] if outcome else []
    return _LawTable(pattern, rows, values)


# ───────────── the rules' texts ─────────────


def rule_text(rules: RuleSet, spec: dict) -> str:
    """The threshold(s) a template names, e.g. "60% 이상", "6~8% 미만" over the size bands, "70~80% 이상" over 수도권."""
    params = spec.get("param", "")
    found = next((f for p in ([params] if isinstance(params, str) else params) if (f := _find(rules, spec, p))), None)
    if not found:
        raise RuleNotFound(f"no rule for the report: {spec} in {rules.track}/{rules.year}")
    values = sorted({r.value for r in found})
    text = "~".join(format_decimal(v) for v in dict.fromkeys((values[0], values[-1])))
    if spec.get("number_only"):
        return text
    return f"{text}{found[0].unit or ''} {COMPARATOR_TEXT[found[0].comparator]}".strip()


def _find(rules: RuleSet, spec: dict, param: str) -> list:
    found = []
    for school_type in spec.get("schools", list(SchoolType)):
        of_type = RuleSet(rules.rules, rules.track, str(school_type), rules.course_type, rules.year, rules.tenant_id)
        variants = ([spec["variant"]] if "variant" in spec
                    else sorted({r.variant for r in rules.rules if r.indicator == spec["indicator"]}))
        for variant in variants:
            found += of_type.candidates(spec["indicator"], variant=variant, param=param)
    return found


def formula_text(rules: RuleSet, name: str) -> str:
    """``tuition``, ``lang_new.before``: the rule REPORT_FORMULA of the year; a year closed without it uses the seed's."""
    variant, _, param = name.partition(".")
    rule = rules.find("REPORT_FORMULA", variant=variant, param=param)
    if rule is None:
        year = rules.year if rules.year in seed_years() else max(seed_years())
        rule = next(r for r in load_seed_rules(year)
                    if (r.indicator, r.variant, r.param) == ("REPORT_FORMULA", variant, param))
    return rule.value_text


# ───────────── 소명 내용 ─────────────


def _short(label: str) -> str:
    """A 소명 유형 without its explanation: "편입·재입학 (국내 타 대학 재학)" → "편입·재입학"."""
    return re.split(r" \(|:", label)[0].strip()


def _claims(indicator: str, outcome) -> Iterable[tuple[int | None, str, str, str | None]]:
    """(code, 학번, 사유, 메모) of the 소명 that changed the value, one per student and 사유."""
    if indicator == Indicator.TUITION:
        for r in outcome.rows:
            if r.is_claim and r.included_after:
                yield r.claim_reason, r.student_no, r.claim_label, r.claim_memo
    elif indicator == Indicator.LAW_EDU:
        counted, seen = set(outcome.after.detail.get("claims_counted", ())), set()
        for r in sorted(outcome.attendance, key=lambda r: not r.counted_after):  # the row that counts, if any does
            if r.is_claim and r.student_no in counted - seen:
                seen.add(r.student_no)
                yield r.claim_reason, r.student_no, r.claim_label, r.claim_memo
    elif indicator == Indicator.DROPOUT:
        for r in outcome.rows:
            if r.counted:
                yield r.code, r.student_no, _short(CLAIM_CODES[indicator][r.code]), r.other_reason
    else:
        for r in outcome.rows:
            if r.claim_status in (CLAIM_COUNTED, CLAIM_EXCLUDED_NEW):
                label = _short(CLAIM_CODES[indicator][r.claim_code])
                yield r.claim_code, r.student_no, f"{CIRCLED[r.claim_code - 1]} {label}", r.claim_reason


def claim_sentence(indicator: str, outcome) -> str:
    """소명 내용 (WO-27): how many students per 사유 with the 메모 typed for them, no names or 학번; "" without 소명.
    법령교육 has no 소명 값 table, so its sentence also says what the value becomes (WO-26)."""
    if outcome is None:
        return ""
    students: dict[str, set[str]] = {}
    memos: dict[str, dict[str, None]] = {}
    for _, no, label, memo in sorted(_claims(indicator, outcome), key=lambda c: c[0] or 0):  # as the codes are listed
        label = label or "사유 미입력"  # only in a 초안
        students.setdefault(label, set()).add(no)
        if memo := " ".join((memo or "").split()):
            memos.setdefault(label, {})[memo] = None
    if not students:
        return ""
    text = ", ".join(f"{label} {len(nos)}명" + (f"({'; '.join(memos[label])})" if label in memos else "")
                     for label, nos in students.items())
    if indicator == Indicator.LAW_EDU:
        before, after = shown_values(outcome.before), shown_values(outcome.after)
        if before and before != after:
            text += (f". 소명 반영 시 참여학생수 {before['participants']}명 → {after['participants']}명, "
                     f"이수율 {before['ratio']}% → {after['ratio']}%")
    return f"{text} {ROSTER_NOTE}"


# ───────────── the document ─────────────


class _Report:
    def __init__(self, data: ReportData) -> None:
        self.data = data
        self.spec = template.load(data.track)
        self.cover = template.load("cover")
        self.values: dict[str, str] = {}
        for key, outcome in data.outcomes.items():
            if outcome is not None and hasattr(outcome, "after"):
                for stage in ("before", "after"):
                    for name, text in shown_values(getattr(outcome, stage)).items():
                        self.values[f"{key}.{stage}.{name}"] = text
        self.law = _law_table(data.outcomes.get(Indicator.LAW_EDU), self.spec["law"])

    def token(self, name: str) -> str:
        d = self.data
        match name:
            case "year":
                return str(d.year)
            case "last_year":
                return str(d.year - 1)
            case "school":
                return d.school
            case "school_type":
                return self.cover["school_types"][d.rules.school_type]
            case "campus":
                return self.cover["campuses"][d.campus]
        if name.startswith("formula."):
            return formula_text(d.rules, name.removeprefix("formula."))
        return rule_text(d.rules, self.spec["rules"][name])

    def text(self, block: dict) -> str:
        return template.replace_tokens(block.get("text", ""), self.token)

    def blocks(self, blocks: list[dict]) -> list[dict]:
        out = []
        for b in blocks:
            if "table" in b:
                out.append(template.table(b, self.rows(b["rows"])))
            elif "claims" in b:
                if sentence := claim_sentence(b["claims"], self.data.outcomes.get(b["claims"])):
                    out[-1]["keep_next"] = True  # its heading stays on the page of the sentence
                    out.append(template.paragraph({k: v for k, v in b.items() if k != "claims"}, sentence))
            else:
                out.append(template.paragraph(b, self.text(b)))
        return out

    def rows(self, rows: list[dict]) -> list[dict]:
        if not any("repeat" in r for r in rows):
            return [self.row(r, self.values) for r in rows]
        first, following = (next(r for r in rows if r.get("repeat") == part) for part in ("first", "next"))
        length = max(len(self.law.rows), sum("repeat" in r for r in rows))
        values = {**self.values, **self.law.totals(length)}
        out = []
        for r in rows:
            if r is first:
                out += [self.row(following if i else first, {**values, **self.law.row(i)}) for i in range(length)]
            elif r is not following:
                out.append(self.row(r, values))
        return out

    def row(self, row: dict, values: dict[str, str]) -> dict:
        cells = []
        for c in row["cells"]:
            if "value" in c:
                text = values.get(c["value"], "")
            elif "input" in c:
                text = (self.data.inputs.get(c["input"]) or "").strip()
            else:
                text = self.text(c)
            cells.append(template.cell(c, text))
        return {"height": row["height"], "cells": cells}


def build(data: ReportData) -> dict:
    """{page, default, page_number, header, sections: [{blocks, numbered}]}: everything the .docx needs."""
    if data.track not in TRACKS:
        raise ValueError(f"no report for {data.track}")
    fmt = template.load("format")
    report = _Report(data)
    body = report.blocks(report.spec["body"])
    sections = [{"blocks": body, "numbered": True}]
    if data.cover:
        sections = [{"blocks": report.blocks(report.cover["cover"]), "numbered": False},
                    {"blocks": report.blocks(report.spec["toc"]), "numbered": False}, *sections]
    else:
        body[0].pop("page_break", None)  # the document begins with it
    draft, number = fmt["draft"], fmt["page_number"]
    return {
        "page": fmt["page"], "default": template.paragraph({})["font"], "sections": sections,
        "header": template.paragraph({"style": draft["style"]}, draft["header"]) if data.draft else None,
        "page_number": {**template.paragraph({"style": number["style"]}, number["text"]), "start": number["start"]},
    }


def file_name(data: ReportData) -> str:
    """Letters, digits, spaces and . _ - only (WO-29)."""
    fmt = template.load("format")
    school = " ".join(re.sub(r"[^\w .\-]", " ", data.school).split())[:FILE_NAME_LIMIT].strip() or "대학"
    return template.replace_tokens(fmt["file_name"], {
        "school": school, "year": str(data.year), "track": TRACK_KO[data.track],
        "draft": fmt["draft"]["file"] if data.draft else "",
    }.__getitem__)
