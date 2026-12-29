"""Plain inputs and outputs of the calculation modules (no database objects)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from ieqas.rules.engine import RuleSet


@dataclass(frozen=True)
class StudentIn:
    student_no: str
    name: str = ""
    nationality: str = ""
    department: str = ""
    field_group: str = ""
    program_level: str | None = None
    admission_kind: str | None = None
    admission_term: str | None = None
    admission_date: date | None = None
    entry_track: str | None = None
    enrollment_status: str | None = None
    status_changed_on: date | None = None
    english_country: bool = False


@dataclass(frozen=True)
class CalcContext:
    """A tenant's settings (WO-01) plus the rules that apply to it."""

    track: str
    school_type: str
    rules: RuleSet
    is_capital: bool = False
    tuition_basis_option: str = "option1"
    law_basis_option: str = "option1"
    law_exclude_leavers: bool = False
    new_teps_basis: str = "form_326"  # only for a year closed before 2026-12-28 (calc/language.py)
    new_foreign_override_degree: int | None = None
    new_foreign_override_grad: int | None = None
    enrolled_foreign_count: int | None = None
    total_foreign_count: int | None = None
    illegal_stay_count_official: int | None = None
    video30_rule_exists: bool | None = None


@dataclass
class IndicatorValue:
    """One indicator at one stage (소명 전 / 소명 후)."""

    indicator: str
    stage: str
    status: str
    ratio: Decimal | None = None
    numerator: Decimal | None = None
    denominator: Decimal | None = None
    judgment: str | None = None
    threshold: str | None = None
    margin: Decimal | None = None  # 여유폭 in the threshold's unit (positive = safe side)
    unit: str | None = None
    cells: dict[str, int] = field(default_factory=dict)  # form input cells (b..g, n1..d2, enrolled, …)
    warnings: list[str] = field(default_factory=list)
    detail: dict = field(default_factory=dict)
