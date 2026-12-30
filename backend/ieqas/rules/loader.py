"""Load rule seeds from YAML, and convert between ``Rule`` and stored rule rows.

Pure: no database or ORM import. Reading and writing the ``rule_configs`` table is the CMS's job (an adapter
passes rows in and out through ``rule_from_row`` / ``rule_fields``).
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml

from ieqas.rules.engine import Rule, RuleSet

SEED_DIR = Path(__file__).parent / "seed"
TRACK_KO = {"new": "신규인증", "monitoring": "모니터링", "survey": "실태조사"}


def _dec(value: Any) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _date(value: Any) -> date | None:
    if value is None:
        return None
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def seed_years() -> list[int]:
    """The 평가연도 that have rules."""
    return sorted(int(p.stem.rsplit("_", 1)[1]) for p in SEED_DIR.glob("rule_configs_*.yaml"))


def load_seed_rules(year: int = 2026) -> list[Rule]:
    return list(_seed_rules(year))


@lru_cache(maxsize=None)
def _seed_rules(year: int) -> tuple[Rule, ...]:
    """Every rule of a year. A file with ``base`` (WO-R5) holds only what differs from that year: its semesters and
    dates are the base's, moved by the difference in years."""
    doc = yaml.safe_load((SEED_DIR / f"rule_configs_{year}.yaml").read_text(encoding="utf-8"))
    own = _expand(doc)
    if "base" not in doc:
        return tuple(own)
    moved = [move_years(r, year - doc["base"]) for r in load_seed_rules(doc["base"])]
    rules = {_key(r): r for r in moved}
    for gone in doc.get("remove") or []:
        hits = [k for k, r in rules.items() if r.indicator == gone["indicator"]
                and r.variant == gone.get("variant", "") and r.param == gone.get("param", "")
                and r.track in gone.get("tracks", [r.track])]
        if not hits:
            raise ValueError(f"rule_configs_{year}: nothing to remove for {gone}")
        for k in hits:
            del rules[k]
    if status := doc.get("status"):
        rules = {k: replace(r, status=status) for k, r in rules.items()}
    rules.update({_key(r): r for r in own})
    return tuple(rules.values())


def _key(r: Rule) -> tuple:
    """A rule's place in its year."""
    return r.indicator, r.track, r.school_type, r.variant, r.param, r.tier


_DAY = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_TERM = re.compile(r"(\d{4})-([12])")


def _moved(text: str | None, years: int) -> str | None:
    """A date, or a list of semesters, ``years`` later; any other text as it is. The end of February stays the end."""
    if not text:
        return text
    if _DAY.fullmatch(text):
        day = date.fromisoformat(text)
        if (day + timedelta(days=1)).strftime("%m-%d") == "03-01":
            return (date(day.year + years, 3, 1) - timedelta(days=1)).isoformat()
        return day.replace(year=day.year + years).isoformat()
    parts = [p.strip() for p in text.split(",")]
    if all(_TERM.fullmatch(p) for p in parts):
        return ",".join(f"{int(p[:4]) + years}-{p[5]}" for p in parts)
    return text


def move_years(rule: Rule, years: int) -> Rule:
    """The same rule for the 평가연도 ``years`` later: semesters and dates move, thresholds and test dates do not."""
    param, value = _moved(rule.param, years), _moved(rule.value_text, years)
    source = rule.source
    if (param, value) != (rule.param, rule.value_text):
        source = f"{rule.year}년 기준에서 {abs(years)}년 {'뒤로' if years > 0 else '앞으로'} 옮김: {rule.source}"
    return replace(rule, year=rule.year + years, param=param, value_text=value, source=source,
                   rule_key=".".join(p for p in (rule.indicator, rule.track, rule.school_type, rule.variant, param,
                                                 f"t{rule.tier}" if rule.tier is not None else "") if p))


def _expand(doc: dict) -> list[Rule]:
    rules: list[Rule] = []
    for entry in doc.get("rules") or []:
        for track in entry["tracks"]:
            for school_type in entry["school_types"]:
                variant = str(entry.get("variant", "") or "")
                param = str(entry.get("param", "") or "")
                tier = entry.get("tier")
                mapping_key = entry.get("mapping_key")
                if mapping_key and "{track_ko}" in mapping_key:
                    mapping_key = mapping_key.replace("{track_ko}", TRACK_KO[track])
                rule_key = ".".join(
                    part for part in (entry["indicator"], track, school_type, variant, param,
                                      f"t{tier}" if tier is not None else "") if part
                )
                value_text = entry.get("value_text")
                rules.append(
                    Rule(
                        rule_key=rule_key,
                        indicator=entry["indicator"],
                        track=track,
                        school_type=school_type,
                        course_type=doc["course_type"],
                        year=doc["year"],
                        variant=variant,
                        param=param,
                        tier=tier,
                        lower_bound=_dec(entry.get("lower")),
                        upper_bound=_dec(entry.get("upper")),
                        comparator=entry.get("comparator"),
                        value=_dec(entry.get("value")),
                        value_text=None if value_text is None else str(value_text),
                        unit=entry.get("unit"),
                        outcome=entry.get("outcome"),
                        valid_from=_date(entry.get("valid_from")),
                        valid_to=_date(entry.get("valid_to")),
                        mapping_key=mapping_key,
                        source=entry.get("source"),
                        status=entry.get("status", "확정"),
                    )
                )
    return rules


def _cell_map(year: int) -> dict:
    return yaml.safe_load((SEED_DIR / f"form_cell_map_{year}.yaml").read_text(encoding="utf-8"))


def load_table_cells(year: int = 2026) -> dict[str, dict]:
    """The sheets of 별첨1 표 입력, by 정성 지표 (``ieqas/qualitative/tables.py``)."""
    return _cell_map(year)["tables"]


def load_seed_cell_map(year: int = 2026) -> list[dict]:
    doc = _cell_map(year)
    rows = []
    for sheet in doc["sheets"]:
        for key, cell in sheet["cells"].items():
            stage, _, field = key.partition(".")
            rows.append(
                {
                    "track": sheet["track"],
                    "year": doc["year"],
                    "indicator": sheet["indicator"],
                    "stage": stage,
                    "field": field,
                    "sheet_name": sheet["sheet"],
                    "cell": str(cell),
                }
            )
    return rows


RULE_FIELDS = (
    "rule_key", "indicator", "track", "school_type", "course_type", "year", "variant", "param", "tier",
    "lower_bound", "upper_bound", "comparator", "value", "value_text", "unit", "outcome", "valid_from", "valid_to",
    "mapping_key", "source", "status", "tenant_id",
)


def rule_fields(rule: Rule) -> dict[str, Any]:
    """The column values of a stored rule row (``rule_configs``) for ``rule``."""
    return {name: getattr(rule, name) for name in RULE_FIELDS}


def rule_from_row(row: Any) -> Rule:
    """A ``Rule`` from any object with the ``rule_configs`` column attributes (e.g. an ORM row)."""
    values = {name: getattr(row, name) for name in RULE_FIELDS}
    values["variant"] = values["variant"] or ""
    values["param"] = values["param"] or ""
    return Rule(**values)


def rule_values(rule: Rule) -> dict[str, Any]:
    """``rule`` as plain JSON values, to keep with a closed 평가연도 (WO-U7)."""
    return {k: v if v is None or isinstance(v, str | int) else str(v) for k, v in rule_fields(rule).items()}


def rule_from_values(values: dict[str, Any]) -> Rule:
    """The rule :func:`rule_values` wrote."""
    out = dict(values)
    for name in ("lower_bound", "upper_bound", "value"):
        out[name] = _dec(out[name])
    for name in ("valid_from", "valid_to"):
        out[name] = _date(out[name])
    out["tenant_id"] = None if out["tenant_id"] is None else UUID(out["tenant_id"])
    return Rule(**out)


def seed_ruleset(*, track: str, school_type: str, year: int = 2026, course_type: str = "degree") -> RuleSet:
    """RuleSet straight from the seed file (no database), used by calculation tests."""
    return RuleSet(load_seed_rules(year), track=track, school_type=school_type, course_type=course_type, year=year)
