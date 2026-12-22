"""Run every indicator and the verdict for one school (WO §4), and shape the results as JSON.

Pure: ``TenantData`` holds a school's rows as the calculation modules' plain inputs, ``calculate``
turns them into outcomes (소명 전/후) and the track verdict. Loading the rows and storing the
results is the CMS's job (``api/services/ieqas_recalc.py``). Ported from settleon-NRF
``app/services/recalc.py`` (its pure half).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from decimal import Decimal

from ieqas.calc.dropout import DropoutClaimIn, DropoutDisclosureIn, compute_dropout
from ieqas.calc.illegal_stay import IllegalStayIn, compute_illegal_stay
from ieqas.calc.language import AttendanceIn, LangClaimIn, LanguageScoreIn, compute_lang_enrolled, compute_lang_new
from ieqas.calc.law_edu import LawAttendanceIn, LawProgramIn, compute_law_edu
from ieqas.calc.tuition import DomesticIn, TuitionRecordIn, compute_tuition
from ieqas.calc.types import CalcContext, IndicatorValue, StudentIn
from ieqas.calc.verdict import LABELS, VerdictOut, compute_verdict
from ieqas.calc.video30 import compute_video30
from ieqas.core.decimal_utils import format_decimal
from ieqas.domain import Indicator, Judgment

# Display order of the indicators (지표 종합).
ORDER = (
    Indicator.ILLEGAL_STAY, Indicator.DROPOUT, Indicator.TUITION, Indicator.LAW_EDU,
    Indicator.LANG_NEW, Indicator.LANG_ENROLLED, Indicator.VIDEO30,
)


@dataclass
class TenantData:
    students: dict[str, StudentIn] = field(default_factory=dict)
    tuition: list[TuitionRecordIn] = field(default_factory=list)
    domestic: list[DomesticIn] = field(default_factory=list)
    law_programs: list[LawProgramIn] = field(default_factory=list)
    law_attendance: list[LawAttendanceIn] = field(default_factory=list)
    scores: list[LanguageScoreIn] = field(default_factory=list)
    claims_new: list[LangClaimIn] = field(default_factory=list)
    claims_enrolled: list[LangClaimIn] = field(default_factory=list)
    claims_dropout: list[DropoutClaimIn] = field(default_factory=list)
    attendance: dict[str, AttendanceIn] = field(default_factory=dict)
    evidence: set[tuple[str, str]] = field(default_factory=set)  # (indicator, student_no) with an evidence file
    dropout: DropoutDisclosureIn | None = None
    illegal: list[IllegalStayIn] = field(default_factory=list)
    video30_text: str | None = None


@dataclass
class Calculation:
    outcomes: dict  # indicator → outcome with .before/.after (None when the track has no such indicator)
    verdict: VerdictOut


def calculate(data: TenantData, ctx: CalcContext) -> Calculation:
    s = data.students
    dropout = compute_dropout(data.dropout, s, ctx, data.claims_dropout,
                              frozenset(i.student_no for i in data.illegal))
    dropout_passed = dropout is not None and dropout.after.judgment == Judgment.MET
    outcomes = {
        Indicator.TUITION: compute_tuition(data.tuition, s, data.domestic, ctx),
        Indicator.LAW_EDU: compute_law_edu(s, data.law_programs, data.law_attendance, ctx),
        Indicator.LANG_NEW: compute_lang_new(s, data.scores, data.claims_new, ctx),
        Indicator.LANG_ENROLLED: compute_lang_enrolled(s, data.scores, data.claims_enrolled, ctx, data.attendance),
        Indicator.DROPOUT: dropout,
        Indicator.ILLEGAL_STAY: compute_illegal_stay(data.illegal, s, ctx, dropout_passed=dropout_passed),
        Indicator.VIDEO30: compute_video30(ctx, data.video30_text),
    }
    return Calculation(outcomes, compute_verdict(outcomes, ctx))


def jsonable(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, date | datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [jsonable(v) for v in value]
    if isinstance(value, set | frozenset):
        return sorted(jsonable(v) for v in value)
    return value


def value_detail(value: IndicatorValue) -> dict:
    """What a stored result keeps besides its numbers: form cells, warnings, detail, 여유폭."""
    margin = format_decimal(value.margin) if value.margin is not None else None
    return jsonable({"cells": value.cells, "warnings": value.warnings, "detail": value.detail,
                     "margin": margin, "unit": value.unit})


def stage_dict(v: IndicatorValue) -> dict:
    """One stage as the API returns it (detail pages and the 소명 screen)."""
    return {"stage": v.stage, "status": v.status, "ratio": jsonable(v.ratio), "numerator": jsonable(v.numerator),
            "denominator": jsonable(v.denominator), "judgment": v.judgment, "threshold": v.threshold,
            **value_detail(v)}


def outcome_body(indicator: str, outcome) -> dict:
    """Both stages plus the row-level reasons of one indicator (computed on demand; not stored)."""
    body = {"indicator": indicator, "label": LABELS.get(indicator, indicator),
            "before": stage_dict(outcome.before), "after": stage_dict(outcome.after)}
    if hasattr(outcome, "rows"):
        body["rows"] = jsonable([asdict(r) for r in outcome.rows])
    if hasattr(outcome, "programs"):
        body["programs"] = jsonable([asdict(p) for p in outcome.programs])
        body["population"] = outcome.population
        body["excluded_leavers"] = outcome.excluded_leavers
    return body
