"""IEQAS v2.3 recalculation for one school: CMS rows → core inputs → 소명 전/후 results + verdict.

The calculation itself is the pure core (``ieqas.pipeline.calculate``); this module only
translates. ``load_data`` reads the CMS tables into ``TenantData`` (codes through
``ieqas_vocab``), ``context_for`` turns the school's settings into a ``CalcContext``, and
``persist`` replaces the school's stage rows in ``indicator_results`` (stage before/after; the
old yearly rows with stage NULL are left alone, decision #48) and its ``verdict_results`` row.

Upload confirms, settings saves, record edits and POST /admin/recalc-all call
``recalculate_quietly`` after the old recalc; GET/POST /ieqas/* read and refresh the results.
"""

from __future__ import annotations

import logging

from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import eval_year_for
from api.services import ieqas_vocab as vocab
from api.services import years
from ieqas.calc.dropout import DropoutClaimIn, DropoutDisclosureIn
from ieqas.calc.illegal_stay import IllegalStayIn
from ieqas.calc.language import AttendanceIn, LangClaimIn, LanguageScoreIn
from ieqas.calc.law_edu import LawAttendanceIn, LawProgramIn
from ieqas.calc.tuition import DomesticIn, TuitionRecordIn
from ieqas.calc.types import CalcContext, StudentIn
from ieqas.domain import CLAIM_HIDDEN, Indicator, Judgment
from ieqas.pipeline import Calculation, TenantData, calculate, jsonable, value_detail
from ieqas.rules.engine import RuleSet
from ieqas.rules.loader import rule_from_row, rule_from_values
from models import (
    AttendanceRecord,
    ClaimEvidenceFile,
    DeptFieldMap,
    DisclosureValue,
    DomesticTuitionInput,
    ExemptionRecord,
    IllegalStayConfirmation,
    IndicatorResult,
    LanguageScore,
    LawEducationCompletion,
    LawEducationSession,
    RuleConfig,
    Student,
    Tenant,
    TuitionRecord,
    VerdictResult,
)

log = logging.getLogger(__name__)

# indicator_results.passed for a stage row, so a reader that only knows `passed` still reads it right.
_PASSED = {Judgment.MET: True, Judgment.NOT_POOR: True, Judgment.NOT_MET: False, Judgment.POOR: False}


def _core(mapping, code: str | None) -> str | None:
    value = vocab.to_core(mapping, code)
    return None if value is None else str(value)


async def load_ruleset(session: AsyncSession, tenant: Tenant, track: str | None = None) -> RuleSet:
    """The national rules for the school's evaluation year and course, with its own overrides; a closed year uses the
    ones it was closed with.

    ``track`` previews another track (X-04 tabs); by default the school's own.
    """
    year = eval_year_for(tenant)
    if (kept := await years.frozen(session, tenant)) is not None:
        rules = [rule_from_values(r) for r in kept["rules"]]
    else:
        rules = [rule_from_row(r) for r in await session.scalars(select(RuleConfig).where(
            RuleConfig.year == year,
            RuleConfig.course_type == tenant.course_type,
            or_(RuleConfig.tenant_id.is_(None), RuleConfig.tenant_id == tenant.id),
        ))]
    return RuleSet(rules, track=track or tenant.track,
                   school_type=_core(vocab.SCHOOL_TYPE, tenant.school_type),
                   course_type=tenant.course_type, year=year, tenant_id=tenant.id)


def context_for(tenant: Tenant, rules: RuleSet, track: str | None = None) -> CalcContext:
    return CalcContext(
        track=track or tenant.track, school_type=_core(vocab.SCHOOL_TYPE, tenant.school_type), rules=rules,
        is_capital=vocab.is_capital(tenant.sido, tenant.region, rules.items("REGION_CAPITAL")),
        tuition_basis_option=tenant.tuition_basis_option, law_basis_option=tenant.law_basis_option,
        law_exclude_leavers=tenant.law_exclude_leavers, new_teps_basis=tenant.new_teps_basis,
        new_foreign_override_degree=tenant.new_foreign_override_degree,
        new_foreign_override_grad=tenant.new_foreign_override_grad,
        enrolled_foreign_count=tenant.enrolled_foreign_count, total_foreign_count=tenant.total_foreign_count,
        illegal_stay_count_official=tenant.illegal_stay_count_official,
        video30_rule_exists=tenant.video30_rule_exists,
    )


def _row_nos(rows) -> list[int]:
    """The form row number of each row; rows stored before v2.3 have none and get their order."""
    return [r.row_no if r.row_no is not None else i for i, r in enumerate(rows, start=1)]


async def load_dept_map(session: AsyncSession, tenant: Tenant) -> dict[str, str]:
    """학과 → 계열; a closed year has the one it was closed with."""
    if (kept := await years.frozen(session, tenant)) is not None:
        return dict(kept["dept_map"])
    return dict((await session.execute(select(DeptFieldMap.department, DeptFieldMap.field_group).where(
        DeptFieldMap.tenant_id == tenant.id, DeptFieldMap.course_type == tenant.course_type))).all())


async def load_students(session: AsyncSession, tenant: Tenant) -> dict[str, StudentIn]:
    """Form (1) as core inputs; an empty 계열 is filled from the 학과 → 계열 map (#53)."""
    course = tenant.course_type
    dept_map = await load_dept_map(session, tenant)
    students = (await session.scalars(select(Student).where(
        Student.tenant_id == tenant.id, Student.course_type == course).order_by(Student.student_no))).all()
    return {
        s.student_no: StudentIn(
            student_no=s.student_no, name=s.name, nationality=s.nationality or "", department=s.department or "",
            field_group=s.field_group or dept_map.get(s.department or "", ""),
            program_level=_core(vocab.DEGREE_PROGRAM, s.degree_program),
            admission_kind=_core(vocab.ADMISSION_KIND, s.admission_kind),
            admission_term=s.admission_term, admission_date=s.admission_date,
            entry_track=_core(vocab.ENTRY_TRACK, s.entry_track),
            enrollment_status=_core(vocab.ACADEMIC_STATUS, s.academic_status),
            status_changed_on=s.status_changed_on, english_country=s.english_country,
        )
        for s in students
    }


async def load_data(session: AsyncSession, tenant: Tenant, rules: RuleSet) -> TenantData:
    tid, course = tenant.id, tenant.course_type

    async def rows(model, *where, order=()):
        return (await session.scalars(select(model).where(model.tenant_id == tid, *where).order_by(*order))).all()

    def by_row(model):  # form tables: row order as uploaded, then a stable tiebreak
        return (model.row_no.asc().nulls_last(), model.student_no, model.id)

    data = TenantData(video30_text=tenant.video30_rule_text)
    data.evidence = {(f.indicator, f.student_no) for f in await rows(ClaimEvidenceFile, ClaimEvidenceFile.course_type == course)}
    data.students = await load_students(session, tenant)

    tuition = await rows(TuitionRecord, order=by_row(TuitionRecord))
    data.tuition = [
        TuitionRecordIn(
            row_no=no, student_no=r.student_no, semester=r.semester or "", billed_amount=r.billed_amount,
            paid_date=r.paid_date, payment_method=r.payment_method, refunded_or_leave=r.refunded_or_leave,
            scholarship_amount=int(r.scholarship or 0), scholarship_type=r.scholarship_type,
            scholarship_paid_date=r.scholarship_paid_date, note=r.note, is_claim=r.is_claim,
            claim_reason=r.claim_reason, claim_memo=r.claim_memo,
            claim_evidence=(Indicator.TUITION, r.student_no) in data.evidence,
            refunded=r.refunded, returned_on=r.returned_on, scholarship_confirmed=r.scholarship_confirmed,
            scholarship_settled=r.scholarship_settled,
            # 납입액 / 납부액 (U-18); only shown when 고지액 is missing
            paid_amount=int(r.tuition_paid) if r.tuition_paid else None,
        )
        for no, r in zip(_row_nos(tuition), tuition)
    ]
    data.domestic = [
        DomesticIn(d.semester, d.student_count, d.tuition_total, d.scholarship_total)
        for d in await rows(DomesticTuitionInput, DomesticTuitionInput.course_type == course,
                            order=(DomesticTuitionInput.semester,))
    ]
    # Form (9): session_no = 프로그램ID, topic = 주요내용 (#47). A session stored without a date cannot be
    # placed in the 교육기간, so it is left out; without 교육시간 it counts as 0 minutes. Both are 미입력 (WO-18).
    for p in await rows(LawEducationSession, order=(LawEducationSession.session_no,)):
        minutes = p.minutes if p.minutes is not None else (p.hours * 60 if p.hours is not None else None)
        gaps = {f for f, blank in (("edu_date", p.education_date is None), ("minutes", minutes is None)) if blank}
        if gaps:
            data.law_program_gaps[p.session_no] = gaps
        if p.education_date is not None:
            data.law_programs.append(LawProgramIn(p.session_no, p.name or p.topic or p.session_no, p.education_date,
                                                  int(minutes or 0), p.mandatory_included, p.topic or ""))
    attendance = await rows(LawEducationCompletion, order=by_row(LawEducationCompletion))
    data.law_attendance = [
        LawAttendanceIn(no, a.student_no, a.session_no or "", a.completed, a.is_claim,
                        (Indicator.LAW_EDU, a.student_no) in data.evidence, a.claim_reason, a.claim_memo)
        for no, a in zip(_row_nos(attendance), attendance)
    ]
    scores = await rows(LanguageScore, LanguageScore.course_type == course, order=by_row(LanguageScore))
    data.scores = [LanguageScoreIn(no, s.student_no, s.test_family, s.score, s.grade, s.test_date)
                   for no, s in zip(_row_nos(scores), scores)]

    for c in await rows(ExemptionRecord, ExemptionRecord.course_type == course, ExemptionRecord.status != CLAIM_HIDDEN,
                        order=(ExemptionRecord.student_no, ExemptionRecord.code, ExemptionRecord.id)):
        has_evidence = bool(c.evidence_ref) or (c.indicator, c.student_no) in data.evidence
        if c.indicator == Indicator.DROPOUT:
            data.claims_dropout.append(DropoutClaimIn(c.student_no, c.code, c.term, c.other_reason, has_evidence))
            continue
        if c.indicator == Indicator.LAW_EDU:  # a 소명자 without a form (7) row (WO-V3)
            data.law_attendance.append(LawAttendanceIn(len(data.law_attendance) + 1, c.student_no, "", True, True,
                                                       has_evidence, c.code, c.other_reason, has_row=False))
            continue
        claim = LangClaimIn(c.student_no, c.code, c.status, c.other_reason, has_evidence, c.pretest_score,
                            c.completed_on)
        (data.claims_new if c.indicator == Indicator.LANG_NEW else data.claims_enrolled).append(claim)

    data.attendance = {
        a.student_no: AttendanceIn(a.student_no, a.attendance_rate, a.gpa, a.gpa_letter)
        for a in await rows(AttendanceRecord, order=by_row(AttendanceRecord))
    }
    data.illegal = [
        IllegalStayIn(r.student_no, r.confirmed_date)
        for r in await rows(IllegalStayConfirmation, IllegalStayConfirmation.confirmed.is_(True),
                            order=by_row(IllegalStayConfirmation))
    ]
    base_year = rules.date("DROPOUT_PERIOD", param="basis_date").year
    disclosure = (await rows(DisclosureValue, DisclosureValue.course_type == course,
                             DisclosureValue.indicator == Indicator.DROPOUT,
                             DisclosureValue.base_year == base_year))
    if disclosure:
        d = disclosure[0]
        data.dropout = DropoutDisclosureIn(d.enrolled, d.dropped, d.claimed_enrolled, d.claimed_dropped)
    return data


async def persist(session: AsyncSession, tenant: Tenant, calc: Calculation) -> None:
    year = eval_year_for(tenant)
    await years.ensure_open(session, tenant.id, year)
    await session.execute(delete(IndicatorResult).where(
        IndicatorResult.tenant_id == tenant.id,
        IndicatorResult.course_type == tenant.course_type,
        IndicatorResult.eval_year == year,
        IndicatorResult.stage.is_not(None),
    ))
    values = []
    for outcome in calc.outcomes.values():
        if outcome is None:  # the track has no such indicator
            continue
        for v in (outcome.before, outcome.after):
            code, applicant_type = vocab.indicator_code(v.indicator)
            values.append(dict(
                tenant_id=tenant.id, course_type=tenant.course_type, eval_year=year, track=tenant.track,
                indicator_code=code, applicant_type=applicant_type, stage=str(v.stage),
                numerator=v.numerator, denominator=v.denominator, calculated_value=v.ratio,
                status=str(v.status), judgment=None if v.judgment is None else str(v.judgment),
                passed=_PASSED.get(v.judgment), threshold_text=v.threshold, detail=value_detail(v),
            ))
    if values:
        await session.execute(pg_insert(IndicatorResult).values(values))

    detail = jsonable(calc.verdict.as_detail())
    stmt = pg_insert(VerdictResult).values(tenant_id=tenant.id, course_type=tenant.course_type, eval_year=year,
                                           track=tenant.track, verdict=calc.verdict.verdict, detail=detail)
    await session.execute(stmt.on_conflict_do_update(
        constraint="uq_verdict_result",
        set_={"track": stmt.excluded.track, "verdict": stmt.excluded.verdict, "detail": stmt.excluded.detail,
              "computed_at": stmt.excluded.computed_at},
    ))


async def compute(session: AsyncSession, tenant: Tenant, track: str | None = None) -> Calculation:
    """Calculate without storing (detail pages show row-level reasons that are not stored).

    ``track`` calculates as if the school were on another track (a preview; never stored).
    """
    rules = await load_ruleset(session, tenant, track)
    return calculate(await load_data(session, tenant, rules), context_for(tenant, rules, track))


async def recalculate(session: AsyncSession, tenant: Tenant) -> Calculation:
    calc = await compute(session, tenant)
    await persist(session, tenant, calc)
    await session.flush()
    return calc


async def recalculate_quietly(session: AsyncSession, tenant_id) -> dict:
    """For the old data-change paths: run v2.3 in a savepoint so a failure here (no rules for the
    evaluation year, a bad row) never undoes the upload or edit that triggered it. A closed year keeps its results
    (a 비자 record can still change then, and no indicator reads it).
    """
    try:
        async with session.begin_nested():
            tenant = await session.get(Tenant, tenant_id)
            if tenant is None:
                return {"ok": False, "error": "tenant not found"}
            if await years.is_closed(session, tenant_id, eval_year_for(tenant)):
                kept = await session.scalar(select(VerdictResult).where(
                    VerdictResult.tenant_id == tenant_id, VerdictResult.course_type == tenant.course_type,
                    VerdictResult.eval_year == eval_year_for(tenant)))
                return {"ok": True, "verdict": kept.verdict, "label": kept.detail["label"]}
            calc = await recalculate(session, tenant)
        return {"ok": True, "verdict": calc.verdict.verdict, "label": calc.verdict.label}
    except Exception as exc:  # noqa: BLE001
        log.warning("IEQAS v2.3 recalc failed for tenant %s: %s", tenant_id, exc)
        return {"ok": False, "error": str(exc)}
