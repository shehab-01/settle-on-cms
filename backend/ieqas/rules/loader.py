"""Load rule seeds from YAML, and convert between ``Rule`` and stored rule rows.

Pure: no database or ORM import. Reading and writing the ``rule_configs`` table is the CMS's job (an adapter
passes rows in and out through ``rule_from_row`` / ``rule_fields``).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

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


def load_seed_rules(year: int = 2026) -> list[Rule]:
    doc = yaml.safe_load((SEED_DIR / f"rule_configs_{year}.yaml").read_text(encoding="utf-8"))
    rules: list[Rule] = []
    for entry in doc["rules"]:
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


def load_seed_cell_map(year: int = 2026) -> list[dict]:
    doc = yaml.safe_load((SEED_DIR / f"form_cell_map_{year}.yaml").read_text(encoding="utf-8"))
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


def seed_ruleset(*, track: str, school_type: str, year: int = 2026, course_type: str = "degree") -> RuleSet:
    """RuleSet straight from the seed file (no database), used by calculation tests."""
    return RuleSet(load_seed_rules(year), track=track, school_type=school_type, course_type=course_type, year=year)
