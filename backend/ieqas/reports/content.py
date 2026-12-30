"""What a report says: the values of the indicator screens, the rules' texts and the 소명 sentences, by the
names that stand for them in the track's form (WO-24~28).

A cell without a value is empty: not applicable, or not entered yet. 0 is "0". "-" is only for a ratio that cannot be
calculated because its denominator is 0 (WO-26).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from ieqas.calc.language import CLAIM_COUNTED, CLAIM_EXCLUDED_NEW
from ieqas.calc.types import IndicatorValue
from ieqas.core.decimal_utils import format_decimal
from ieqas.domain import CLAIM_CODES, Indicator, ResultStatus, SchoolType
from ieqas.rules.engine import COMPARATOR_TEXT, RuleNotFound, RuleSet
from ieqas.rules.loader import TRACK_KO, load_seed_rules, seed_years

TRACKS = ("new", "monitoring", "survey")
LANGUAGE = (Indicator.LANG_NEW, Indicator.LANG_ENROLLED)
LANGUAGE_KO = {Indicator.LANG_NEW: "신입", Indicator.LANG_ENROLLED: "재학"}
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"
ROSTER_NOTE = "(명단은 엑셀 비고란 '소명자' 참조)"
FILE_NAME_LIMIT = 60  # of the school's name
FORMS = Path(__file__).parent
TOKEN = re.compile(r"\$\{([^}]+)\}")


@lru_cache(maxsize=None)
def settings() -> dict:
    """Read only: the caller must not change it."""
    return yaml.safe_load((FORMS / "settings.yaml").read_text(encoding="utf-8"))


def replace_tokens(text: str, value_of: Callable[[str], str]) -> str:
    return TOKEN.sub(lambda m: value_of(m.group(1)), text)


@dataclass(frozen=True)
class ReportData:
    track: str
    year: int
    school: str
    campus: str  # main | branch
    rules: RuleSet  # of the track
    outcomes: dict  # Calculation.outcomes
    inputs: dict[str, str] = field(default_factory=dict)  # the cells the staff write themselves (WO-28)
    draft: bool = False
    cover: bool = True  # 표지·목차 포함
    qualitative: dict = field(default_factory=dict)  # 신규인증: code → ieqas.qualitative.printed.Written
    pictures: dict = field(default_factory=dict)  # id → Picture, those of the texts
    unfinished: bool = False  # 정성 미완: not all of them are 완료 or 해당없음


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
        text = replace_tokens(self.pattern[key], {"number": number, **letters}.__getitem__)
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
    """The threshold(s) a form names, e.g. "60% 이상", "6~8% 미만" over the size bands, "70~80% 이상" over 수도권."""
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


def short_label(label: str) -> str:
    """A 소명 유형 without its explanation: "편입·재입학 (국내 타 대학 재학)" → "편입·재입학"."""
    return re.split(r" \(|:", label)[0].strip()


def language_label(indicator: str, code: int) -> str:
    return f"{CIRCLED[code - 1]} {short_label(CLAIM_CODES[indicator][code])}"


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
                yield r.code, r.student_no, short_label(CLAIM_CODES[indicator][r.code]), r.other_reason
    else:
        for r in outcome.rows:
            if r.claim_status in (CLAIM_COUNTED, CLAIM_EXCLUDED_NEW):
                yield r.claim_code, r.student_no, language_label(indicator, r.claim_code), r.claim_reason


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


class Report:
    def __init__(self, data: ReportData) -> None:
        if data.track not in TRACKS:
            raise ValueError(f"no report for {data.track}")
        self.data = data
        self.values: dict[str, str] = {}
        for key, outcome in data.outcomes.items():
            if outcome is not None and hasattr(outcome, "after"):
                for stage in ("before", "after"):
                    for name, text in shown_values(getattr(outcome, stage)).items():
                        self.values[f"{key}.{stage}.{name}"] = text
        self.law = _law_table(data.outcomes.get(Indicator.LAW_EDU), settings()["law"])

    def field(self, name: str) -> str:
        """What a ``${name}`` in the .hwpx form stands for: a number of the screens, a typed text, a 소명 내용, or a
        :meth:`token` of the texts. The 법령교육 rows are in :meth:`programs`."""
        group, _, rest = name.partition(".")
        if group == "input":
            return (self.data.inputs.get(rest) or "").strip()
        if group == "mark":  # 학교실명 공개여부 of the 우수사례 표지: the one that is not chosen keeps the form's blank
            return self.data.inputs.get(name, "   ")
        if group == "claims":
            if rest == "language":  # one place for the two tables of 언어능력
                found = [(k, claim_sentence(k, self.data.outcomes.get(k))) for k in LANGUAGE]
                return "\n".join(f"({LANGUAGE_KO[k]}) {text}" for k, text in found if text)
            return claim_sentence(rest, self.data.outcomes.get(rest))
        if rest and group in list(Indicator):
            return self.values.get(name, "")
        return self.token(name)

    def programs(self, at_least: int) -> list[dict[str, str]]:
        """The 법령교육 table, a dict of values per row. The totals are in each: their cells go down over the rows."""
        length = max(len(self.law.rows), at_least)
        return [{**self.law.totals(length), **self.law.row(i)} for i in range(length)]

    def token(self, name: str) -> str:
        d = self.data
        match name:
            case "year":
                return str(d.year)
            case "yy":
                return f"{d.year % 100:02d}"
            case "last_year":
                return str(d.year - 1)
            case "school":
                return d.school
            case "school_type":
                return settings()["school_types"][d.rules.school_type]
            case "campus":
                return settings()["campuses"][d.campus]
            case "draft":
                return settings()["draft"]["header"] if d.draft else ""
        if name.startswith("formula."):
            return formula_text(d.rules, name.removeprefix("formula."))
        return rule_text(d.rules, settings()["rules"][name])


def file_name(data: ReportData, kind: str = "file_name") -> str:
    """Letters, digits, spaces and . _ - only (WO-29). ``kind``: the setting with the pattern."""
    names = settings()
    pattern = names.get(f"{kind}_{data.track}", names[kind])
    school = " ".join(re.sub(r"[^\w .\-]", " ", data.school).split())[:FILE_NAME_LIMIT].strip() or "대학"
    return replace_tokens(pattern, {
        "school": school, "year": str(data.year), "track": TRACK_KO[data.track],
        "draft": names["draft"]["file"] if data.draft or data.unfinished else "",
    }.__getitem__)
