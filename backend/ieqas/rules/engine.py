"""Rule Engine: resolves thresholds, tiers, dates and lists from rule_configs (WO-03).

Calculation code asks a :class:`RuleSet` for values by indicator name; it never holds a threshold itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from uuid import UUID

from ieqas.core.decimal_utils import format_decimal
from ieqas.domain import WILDCARD

UNSETTLED = "기준 확인 중"  # a status ending so is shown with the value (WO-R5: "2025 기준 확인 중")
COMPARATOR_TEXT = {"gte": "이상", "gt": "초과", "lte": "이하", "lt": "미만", "eq": ""}


class RuleNotFound(LookupError):
    pass


@dataclass(frozen=True)
class Rule:
    rule_key: str
    indicator: str
    track: str
    school_type: str
    course_type: str
    year: int
    variant: str = ""
    param: str = ""
    tier: int | None = None
    lower_bound: Decimal | None = None
    upper_bound: Decimal | None = None
    comparator: str | None = None
    value: Decimal | None = None
    value_text: str | None = None
    unit: str | None = None
    outcome: str | None = None
    valid_from: date | None = None
    valid_to: date | None = None
    mapping_key: str | None = None
    source: str | None = None
    status: str = "확정"
    tenant_id: UUID | None = None  # CMS tenants.id; None = national default

    def holds(self, x: Decimal | str) -> bool:
        """True when ``x <comparator> threshold``."""
        if self.comparator == "eq":
            return str(x) == (self.value_text if self.value_text is not None else format_decimal(self.value))
        if self.value is None or self.comparator is None:
            raise ValueError(f"rule {self.rule_key} has no numeric comparator")
        x = Decimal(x) if not isinstance(x, Decimal) else x
        match self.comparator:
            case "gte":
                return x >= self.value
            case "gt":
                return x > self.value
            case "lte":
                return x <= self.value
            case "lt":
                return x < self.value
        raise ValueError(f"unknown comparator {self.comparator}")

    def margin(self, x: Decimal | int | None) -> Decimal | None:
        """Distance to the threshold on the safe side: positive = 여유, negative = 부족 (pass and poor rules)."""
        if x is None or self.value is None or self.comparator not in ("gte", "gt", "lt", "lte"):
            return None
        x = Decimal(x) if not isinstance(x, Decimal) else x
        diff = x - self.value if self.comparator in ("gte", "gt") else self.value - x
        return -diff if self.outcome == "poor" else diff

    def in_band(self, n: int | Decimal) -> bool:
        n = Decimal(n)
        if self.lower_bound is not None and n < self.lower_bound:
            return False
        if self.upper_bound is not None and n >= self.upper_bound:
            return False
        return True

    def valid_on(self, on: date | None) -> bool:
        if on is None:
            return True
        if self.valid_from is not None and on < self.valid_from:
            return False
        if self.valid_to is not None and on > self.valid_to:
            return False
        return True

    @property
    def threshold_text(self) -> str:
        shown = self.value_text if self.value is None else format_decimal(self.value)
        unit = self.unit or ""
        text = f"{shown}{unit} {COMPARATOR_TEXT.get(self.comparator or '', '')}".strip()
        if self.outcome == "poor":
            text += " 부실"
        if (self.status or "").endswith(UNSETTLED):  # said wherever the value is shown
            text += f" ({self.status})"
        return text

    @property
    def band_text(self) -> str:
        lo = format_decimal(self.lower_bound)
        hi = format_decimal(self.upper_bound)
        if self.lower_bound in (None, Decimal(0)) and hi is not None:
            return f"{hi}명 미만"
        if hi is None:
            return f"{lo}명 이상"
        return f"{lo}명 이상 {hi}명 미만"

    def items(self) -> list[str]:
        if not self.value_text:
            return []
        return [part.strip() for part in self.value_text.split(",") if part.strip()]

    def as_date(self) -> date:
        if not self.value_text:
            raise ValueError(f"rule {self.rule_key} has no date value")
        return date.fromisoformat(self.value_text)


@dataclass
class RuleSet:
    """Rules that apply to one tenant context. Wildcards ('*') match any track or school type.

    When several rows match, the most specific wins: tenant override > exact track > exact school type.
    A tenant override replaces a whole tier set, so override every tier of an indicator together.
    """

    rules: list[Rule]
    track: str
    school_type: str
    course_type: str
    year: int
    tenant_id: UUID | None = None  # CMS tenants.id; None = national default
    _cache: dict = field(default_factory=dict, repr=False)

    def _score(self, r: Rule) -> int:
        return (4 if r.tenant_id is not None else 0) + (2 if r.track != WILDCARD else 0) + (
            1 if r.school_type != WILDCARD else 0
        )

    def candidates(self, indicator: str, *, variant: str = "", param: str = "", on: date | None = None) -> list[Rule]:
        key = (indicator, variant, param, on)
        if key in self._cache:
            return self._cache[key]
        pool = [
            r
            for r in self.rules
            if r.indicator == indicator
            and r.variant == variant
            and r.param == param
            and r.course_type == self.course_type
            and r.year == self.year
            and r.track in (self.track, WILDCARD)
            and r.school_type in (self.school_type, WILDCARD)
            and r.tenant_id in (None, self.tenant_id)
            and r.valid_on(on)
        ]
        if pool:
            best = max(self._score(r) for r in pool)
            pool = [r for r in pool if self._score(r) == best]
        self._cache[key] = pool
        return pool

    def find(self, indicator: str, *, variant: str = "", param: str = "", on: date | None = None) -> Rule | None:
        pool = [r for r in self.candidates(indicator, variant=variant, param=param, on=on) if r.tier is None]
        if len(pool) > 1:
            raise RuleNotFound(f"ambiguous rule {indicator}/{variant}/{param}: {[r.rule_key for r in pool]}")
        return pool[0] if pool else None

    def get(self, indicator: str, *, variant: str = "", param: str = "", on: date | None = None) -> Rule:
        rule = self.find(indicator, variant=variant, param=param, on=on)
        if rule is None:
            raise RuleNotFound(
                f"no rule {indicator} variant={variant!r} param={param!r} for "
                f"{self.track}/{self.school_type}/{self.course_type}/{self.year}"
            )
        return rule

    def tier(self, indicator: str, n: int | Decimal, *, variant: str = "") -> Rule:
        pool = [r for r in self.candidates(indicator, variant=variant) if r.tier is not None and r.in_band(n)]
        if len(pool) != 1:
            raise RuleNotFound(f"{len(pool)} tiers of {indicator}/{variant} match n={n}")
        return pool[0]

    def params(self, indicator: str, *, variant: str = "") -> list[str]:
        """The params an indicator/variant is split by (e.g. TOEFL IBT old_scale / new_scale)."""
        return sorted({r.param for r in self.rules if r.indicator == indicator and r.variant == variant})

    def has(self, indicator: str, *, variant: str = "", param: str = "") -> bool:
        return bool(self.candidates(indicator, variant=variant, param=param))

    def number(self, indicator: str, *, variant: str = "", param: str = "") -> Decimal:
        rule = self.get(indicator, variant=variant, param=param)
        if rule.value is None:
            raise RuleNotFound(f"rule {rule.rule_key} has no numeric value")
        return rule.value

    def text(self, indicator: str, *, variant: str = "", param: str = "") -> str:
        return self.get(indicator, variant=variant, param=param).value_text or ""

    def items(self, indicator: str, *, variant: str = "", param: str = "") -> list[str]:
        return self.get(indicator, variant=variant, param=param).items()

    def date(self, indicator: str, *, variant: str = "", param: str = "") -> date:
        return self.get(indicator, variant=variant, param=param).as_date()
