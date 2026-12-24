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

from ieqas.calc import missing
from ieqas.calc.dropout import DropoutClaimIn, DropoutDisclosureIn, compute_dropout
from ieqas.calc.illegal_stay import IllegalStayIn, compute_illegal_stay
from ieqas.calc.language import AttendanceIn, LangClaimIn, LanguageScoreIn, compute_lang_enrolled, compute_lang_new
from ieqas.calc.law_edu import LawAttendanceIn, LawProgramIn, compute_law_edu
from ieqas.calc.tuition import DomesticIn, TuitionRecordIn, compute_tuition
from ieqas.calc.tuition import missing_items as tuition_missing_items
from ieqas.calc.types import CalcContext, IndicatorValue, StudentIn
from ieqas.calc.verdict import LABELS, VerdictOut, compute_verdict
from ieqas.calc.video30 import compute_video30
from ieqas.core.decimal_utils import format_decimal
from ieqas.domain import Indicator, Judgment, ResultStatus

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
    # form (9) items the loader found blank, by 프로그램ID (a program without 교육일자 is not in law_programs)
    law_program_gaps: dict[str, set[str]] = field(default_factory=dict)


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
    # 미입력 → 확정 불가 (WO-18). 등록금 marks its own rows (compute_tuition).
    for key, items in student_gaps(data, ctx).items():
        missing.apply(outcomes[key], items)
    return Calculation(outcomes, compute_verdict(outcomes, ctx))


def student_gaps(data: TenantData, ctx: CalcContext) -> dict[str, list[missing.MissingItem]]:
    """미입력 of the indicators judged on form (1) and the 법령교육 forms (all of them, not truncated)."""
    attended = {a.program_id for a in data.law_attendance}
    law_programs = [missing.MissingItem(missing.FORM_LAW_PROGRAMS, f, program_id=pid)
                    for pid, fields in sorted(data.law_program_gaps.items()) if pid in attended
                    for f in sorted(fields)]
    s = data.students
    return {
        Indicator.LAW_EDU: missing.law_missing(s, ctx) + law_programs,
        Indicator.LANG_NEW: missing.lang_new_missing(s, ctx),
        Indicator.LANG_ENROLLED: missing.lang_enrolled_missing(s, ctx),
    }


def missing_list(data: TenantData, calc: Calculation, ctx: CalcContext) -> list[dict]:
    """Every 미입력 item with the indicators it holds back (보완 입력 screen). Indicators the track does
    not use, or that are excluded, are left out."""
    def used(key) -> bool:
        o = calc.outcomes.get(key)
        return o is not None and o.after.status != ResultStatus.EXCLUDED

    by_indicator = dict(student_gaps(data, ctx))
    tuition = calc.outcomes.get(Indicator.TUITION)
    if tuition is not None and data.tuition and data.domestic:
        by_indicator[Indicator.TUITION] = tuition_missing_items(tuition.rows, data.domestic, ctx)
    grouped: dict[missing.MissingItem, list[str]] = {}
    for key in ORDER:
        if key in by_indicator and used(key):
            for item in by_indicator[key]:
                grouped.setdefault(item, []).append(str(key))
    out = []
    for item, indicators in grouped.items():
        student = s.name if item.student_no and (s := data.students.get(item.student_no)) else None
        out.append({**item.as_dict(), "name": student, "indicators": indicators,
                    "indicator_labels": [LABELS.get(k, k) for k in indicators]})
    return sorted(out, key=lambda i: (i["source"], i["field"], i["student_no"] or "", i["semester"] or "",
                                      i["program_id"] or ""))


def optional_list(data: TenantData, calc: Calculation) -> list[dict]:
    """Blank items that hold nothing back because they are read one way (납부방식 = 완납, 복학일 = 학적변동일): shown on
    보완 입력 so the school can correct them."""
    tuition = calc.outcomes.get(Indicator.TUITION)
    out = []
    for row in tuition.rows if tuition is not None else ():
        s = data.students.get(row.student_no)
        out += [{**missing.MissingItem(missing.FORM_TUITION, f, row.student_no, row.semester).as_dict(),
                 "name": s.name if s else None, "indicators": [], "indicator_labels": []} for f in row.optional]
    return sorted(out, key=lambda i: (i["field"], i["student_no"], i["semester"]))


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
        body["attendance"] = jsonable([asdict(a) for a in outcome.attendance])
    return body
