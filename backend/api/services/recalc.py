"""Recalculation: read a tenant's numbers -> engine -> upsert indicator_results
-> audit. One function per indicator; a shared _persist_result does the upsert.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.services.rule_engine import (
    DROPOUT_RATE,
    ILLEGAL_STAY,
    TUITION_BURDEN,
    Verdict,
    compare,
    evaluate_illegal_stay,
    evaluate_ratio_indicator,
    ratio_pct,
    resolve_threshold,
)
from models.domain import (
    DropoutRecord,
    IllegalStayConfirmation,
    LawEducationCompletion,
    LawEducationSession,
    TopikScore,
    TuitionRecord,
)
from models.foundation import AuditLog, Tenant
from models.rule_engine import IndicatorResult

# Indicator codes kept local (rule_engine holds ILLEGAL_STAY / DROPOUT_RATE / TUITION_BURDEN).
KOREAN_LAW_EDU = "KOREAN_LAW_EDU"
LANGUAGE = "LANGUAGE"


def _num(x):
    """int if whole, else float — JSON-safe for audit meta."""
    d = Decimal(x)
    return int(d) if d == d.to_integral_value() else float(d)


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def _persist_result(
    session: AsyncSession,
    *,
    tenant_id,
    code: str,
    eval_year: int,
    numerator: int,
    denominator: int,
    verdict: Verdict,
    action: str,
    applicant_type: str | None = None,
    actor_user_id=None,
) -> IndicatorResult:
    value = _quantize(verdict.calculated_value)
    payload = dict(
        numerator=Decimal(numerator),
        denominator=Decimal(denominator),
        calculated_value=value,
        passed=verdict.passed,
        risk_status=verdict.risk_status,
        threshold_id=verdict.threshold_id,
    )
    stmt = pg_insert(IndicatorResult).values(
        tenant_id=tenant_id,
        indicator_code=code,
        eval_year=eval_year,
        applicant_type=applicant_type,
        **payload,
    ).on_conflict_do_update(
        constraint="uq_indicator_results",
        set_={**payload, "calculated_at": func.now()},
    )
    await session.execute(stmt)

    session.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action=action,
            target_type="indicator_results",
            target_id=None,
            meta={
                "indicator": code,
                "applicant_type": applicant_type,
                "eval_year": eval_year,
                "numerator": _num(numerator),
                "denominator": _num(denominator),
                "calculated_value": str(value),
                "passed": verdict.passed,
                "risk_status": verdict.risk_status,
            },
        )
    )

    at_filter = (
        IndicatorResult.applicant_type == applicant_type
        if applicant_type is not None
        else IndicatorResult.applicant_type.is_(None)
    )
    return await session.scalar(
        select(IndicatorResult).where(
            IndicatorResult.tenant_id == tenant_id,
            IndicatorResult.indicator_code == code,
            IndicatorResult.eval_year == eval_year,
            at_filter,
            IndicatorResult.stage.is_(None),
        )
    )


async def _tenant_or_raise(session: AsyncSession, tenant_id) -> Tenant:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise ValueError(f"tenant {tenant_id} not found")
    return tenant


def illegal_stay_window(eval_year: int) -> tuple[date, date]:
    """최근 1년간 발생 window, aligned to the 법무부 산정일자 convention
    ('24.7.1~'25.6.30 for the 2025 evaluation → [eval-1].7.1 ~ [eval].6.30)."""
    return date(eval_year - 1, 7, 1), date(eval_year, 7, 1)


def dropout_window(eval_year: int) -> tuple[date, date]:
    """편람 산식: 평가 직전년도 3.1 ~ 평가연도 2.28(29) → [eval-1].3.1 ~ [eval].3.1)."""
    return date(eval_year - 1, 3, 1), date(eval_year, 3, 1)


async def recalc_illegal_stay(
    session: AsyncSession, *, tenant_id, eval_year: int, actor_user_id=None
) -> IndicatorResult:
    tenant = await _tenant_or_raise(session, tenant_id)
    win_start, win_end = illegal_stay_window(eval_year)
    illegal = int(
        await session.scalar(
            select(func.count())
            .select_from(IllegalStayConfirmation)
            .where(
                IllegalStayConfirmation.tenant_id == tenant_id,
                # only 확정 rows count toward the numerator (official 산출표)
                IllegalStayConfirmation.confirmed.is_(True),
                # 최근 1년간 발생분만 (multi-year data must not accumulate)
                IllegalStayConfirmation.confirmed_date >= win_start,
                IllegalStayConfirmation.confirmed_date < win_end,
            )
        )
        or 0
    )
    verdict = await evaluate_illegal_stay(
        session,
        cert=tenant.certification_status,
        school=tenant.school_type,
        enrolled=tenant.enrollment_count,
        illegal=illegal,
        eval_year=eval_year,
    )
    if not verdict.matched:
        raise ValueError("no illegal-stay threshold matched — is the seed loaded?")
    return await _persist_result(
        session,
        tenant_id=tenant_id,
        code=ILLEGAL_STAY,
        eval_year=eval_year,
        numerator=illegal,
        denominator=tenant.enrollment_count,
        verdict=verdict,
        action="RECALC_ILLEGAL_STAY",
        actor_user_id=actor_user_id,
    )


async def recalc_dropout(
    session: AsyncSession, *, tenant_id, eval_year: int, actor_user_id=None
) -> IndicatorResult:
    tenant = await _tenant_or_raise(session, tenant_id)
    win_start, win_end = dropout_window(eval_year)
    dropouts = int(
        await session.scalar(
            select(func.count())
            .select_from(DropoutRecord)
            .where(
                DropoutRecord.tenant_id == tenant_id,
                # 편람 산식 window: 평가 직전년도 3.1 ~ 평가연도 2월 말
                DropoutRecord.dropout_date >= win_start,
                DropoutRecord.dropout_date < win_end,
            )
        )
        or 0
    )
    verdict = await evaluate_ratio_indicator(
        session,
        code=DROPOUT_RATE,
        cert=tenant.certification_status,
        school=tenant.school_type,
        denominator=tenant.enrollment_count,
        numerator=dropouts,
        eval_year=eval_year,
    )
    if not verdict.matched:
        raise ValueError("no dropout threshold matched — is the seed loaded?")
    return await _persist_result(
        session,
        tenant_id=tenant_id,
        code=DROPOUT_RATE,
        eval_year=eval_year,
        numerator=dropouts,
        denominator=tenant.enrollment_count,
        verdict=verdict,
        action="RECALC_DROPOUT",
        actor_user_id=actor_user_id,
    )


async def recalc_law_education(
    session: AsyncSession, *, tenant_id, eval_year: int, actor_user_id=None
) -> IndicatorResult:
    tenant = await _tenant_or_raise(session, tenant_id)
    # 차수 that covered the mandatory topics (성폭력·성매매·가정폭력). A completion only
    # counts if it's tied to such a session — or has no 차수 link (legacy/simple upload).
    mandatory_sessions = select(LawEducationSession.session_no).where(
        LawEducationSession.tenant_id == tenant_id,
        LawEducationSession.mandatory_included.is_(True),
    )
    completed = int(
        await session.scalar(
            select(func.count())
            .select_from(LawEducationCompletion)
            .where(
                LawEducationCompletion.tenant_id == tenant_id,
                LawEducationCompletion.completed.is_(True),
                or_(
                    LawEducationCompletion.session_no.is_(None),
                    LawEducationCompletion.session_no.in_(mandatory_sessions),
                ),
            )
        )
        or 0
    )
    verdict = await evaluate_ratio_indicator(
        session,
        code=KOREAN_LAW_EDU,
        cert=tenant.certification_status,
        school=tenant.school_type,
        denominator=tenant.enrollment_count,
        numerator=completed,
        eval_year=eval_year,
    )
    if not verdict.matched:
        raise ValueError("no law-education threshold matched — is the seed loaded?")
    return await _persist_result(
        session,
        tenant_id=tenant_id,
        code=KOREAN_LAW_EDU,
        eval_year=eval_year,
        numerator=completed,
        denominator=tenant.enrollment_count,
        verdict=verdict,
        action="RECALC_LAW_EDUCATION",
        actor_user_id=actor_user_id,
    )


async def recalc_tuition(
    session: AsyncSession, *, tenant_id, eval_year: int, actor_user_id=None
) -> IndicatorResult:
    """Tuition burden = avg net tuition (foreign) / avg net tuition (domestic) x 100.

    Foreign average is computed from tuition_records (net = paid - scholarship);
    domestic average is the tenant baseline. GRAD-school exclusion for general
    universities is a data-scoping refinement (not applied in MVP).
    """
    tenant = await _tenant_or_raise(session, tenant_id)
    if not tenant.domestic_avg_net_tuition or tenant.domestic_avg_net_tuition == 0:
        raise ValueError(
            "tenant.domestic_avg_net_tuition is not set — set the baseline first"
        )

    # 편람: 장학금 중 '실질적 생활비 지원 금액'(기숙사비 대납 등)은 장학금이 아니므로
    # 차감 대상에서 제외 → effective 장학금 = max(장학금 − 생활비지원, 0).
    effective_scholarship = func.greatest(
        func.coalesce(TuitionRecord.scholarship, 0)
        - func.coalesce(TuitionRecord.living_support, 0),
        0,
    )
    cnt, net_sum = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(
                    func.sum(TuitionRecord.tuition_paid - effective_scholarship),
                    0,
                ),
            ).where(
                TuitionRecord.tenant_id == tenant_id,
                # 미납 students are excluded from the average (official 산출표)
                TuitionRecord.registered.is_(True),
            )
        )
    ).one()
    if not cnt:
        raise ValueError("no registered tuition records for tenant — upload tuition first")

    foreign_avg = (Decimal(net_sum) / Decimal(cnt)).quantize(Decimal("0.01"))
    domestic_avg = Decimal(tenant.domestic_avg_net_tuition)

    verdict = await evaluate_ratio_indicator(
        session,
        code=TUITION_BURDEN,
        cert=tenant.certification_status,
        school=tenant.school_type,
        numerator=foreign_avg,
        denominator=domestic_avg,
        bucket_count=tenant.enrollment_count,  # tuition tiers ignore size; any value matches
        region=tenant.region,
        eval_year=eval_year,
    )
    if not verdict.matched:
        raise ValueError("no tuition threshold matched — is the seed loaded?")
    return await _persist_result(
        session,
        tenant_id=tenant_id,
        code=TUITION_BURDEN,
        eval_year=eval_year,
        numerator=foreign_avg,
        denominator=domestic_avg,
        verdict=verdict,
        action="RECALC_TUITION",
        actor_user_id=actor_user_id,
    )


# 세종학당 과정 서열 (편람: 신입 = required TOPIK급과 동일 서열, 재학 동일).
_SEJONG_LEVELS = {"초급1": 1, "초급2": 2, "중급1": 3, "중급2": 4, "고급1": 5, "고급2": 6}
_NUM_RE = re.compile(r"(\d+)")


def _meets_language_requirement(row: TopikScore, req_level: int, eval_year: int) -> bool:
    """편람 대체 인정 기준 (p.52/54): the required KIIP 단계 / 세종 과정은 required
    TOPIK 급수와 같은 숫자 서열이고, KIIP 사전평가 점수 기준은 20×단계+1점이다.
      TOPIK req 2/3/4 ↔ KIIP 2/3/4단계 (사전평가 41/61/81점) ↔ 세종 초급2/중급1/중급2
    TOEFL은 영어트랙 고정 기준(PBT 530 / iBT 59), LANG_PROG(어학연수 1년+자체평가)는
    '26년 평가부터 인정.
    """
    ctype = (row.competency_type or "TOPIK").upper()
    if ctype == "TOPIK":
        if row.topik_level is not None:
            return row.topik_level >= req_level
        # official 산출표 (sheet 11) has no TOPIK등급 column — the grade arrives
        # in 인정등급/이수단계 (e.g. "3급", "TOPIK 4급").
        m = re.search(r"([1-6])\s*급?", str(row.recognized_level or ""))
        return bool(m) and int(m.group(1)) >= req_level

    text = str(row.recognized_level or "").strip()
    if not text:
        return False

    if ctype == "KIIP":
        m = re.search(r"(\d+)\s*단계", text)
        if m:
            return int(m.group(1)) >= req_level
        m = re.search(r"(\d+)\s*점", text)
        if m:
            return int(m.group(1)) >= 20 * req_level + 1
        m = _NUM_RE.search(text)
        if m:  # bare number: ≤6 → 단계, otherwise 사전평가 점수
            n = int(m.group(1))
            return n >= req_level if n <= 6 else n >= 20 * req_level + 1
        return False

    if ctype == "SEJONG":
        norm = text.replace(" ", "")
        for name, lvl in _SEJONG_LEVELS.items():
            if name in norm:
                return lvl >= req_level
        return False

    if ctype == "TOEFL":
        m = _NUM_RE.search(text)
        if not m:
            return False
        score = int(m.group(1))
        # iBT scores are ≤120; PBT 310–677 — 200 splits the ranges safely.
        return score >= 59 if ("ibt" in text.lower() or score < 200) else score >= 530

    if ctype == "LANG_PROG":
        if eval_year < 2026:  # '26년 평가부터 인정 (편람 p.52)
            return False
        m = re.search(r"([1-6])", text)  # "TOPIK 3급 수준" 자체평가 인정급
        return bool(m) and int(m.group(1)) >= req_level

    return False


async def _topik_counts(
    session: AsyncSession,
    tenant,
    applicant_type: str,
    req_level: int,
    eval_year: int,
) -> tuple[int, int]:
    """(qualified, denominator) for one applicant_type.

    편람 분모 (p.51): ENROLLED = 재적 유학생 수(4.1 기준) → tenant.enrollment_count.
    NEW = 신입 유학생 수(직전 2학기+당해 1학기 신·편입 전원) → tenant.new_student_count;
    unset → uploaded NEW-row count (the official 서식 lists every new student, so a
    complete sheet's row count IS the 분모).
    """
    rows = (
        await session.execute(
            select(TopikScore).where(
                TopikScore.tenant_id == tenant.id,
                TopikScore.applicant_type == applicant_type,
            )
        )
    ).scalars().all()
    numer = sum(
        1 for r in rows if _meets_language_requirement(r, req_level, eval_year)
    )
    if applicant_type == "ENROLLED":
        denom = int(tenant.enrollment_count or 0)
    else:
        denom = (
            int(tenant.new_student_count)
            if tenant.new_student_count is not None
            else len(rows)
        )
    return numer, denom


async def recalc_language(
    session: AsyncSession, *, tenant_id, eval_year: int, actor_user_id=None
) -> list[IndicatorResult]:
    """Language proficiency: two sub-rates (NEW, ENROLLED), each stored as its own
    indicator_results row (applicant_type). Overall LANGUAGE pass = both pass —
    that AND is computed by the summary endpoint.

    For each applicant_type: resolve the threshold (which carries required_grade +
    the completion-rate bar), then rate = qualified / 편람 분모 × 100, where the
    분모 is 재적 (ENROLLED) or 신입 유학생 수 (NEW) — see _topik_counts.
    """
    tenant = await _tenant_or_raise(session, tenant_id)
    results: list[IndicatorResult] = []
    for applicant_type in ("NEW", "ENROLLED"):
        row = await resolve_threshold(
            session,
            code=LANGUAGE,
            cert=tenant.certification_status,
            school=tenant.school_type,
            count=tenant.enrollment_count,
            eval_year=eval_year,
            applicant_type=applicant_type,
        )
        if row is None:
            raise ValueError(
                f"no LANGUAGE threshold for {applicant_type} — is the seed loaded?"
            )
        req_level = int(row.required_grade.split("_")[1]) if row.required_grade else 0
        numer, denom = await _topik_counts(
            session, tenant, applicant_type, req_level, eval_year
        )
        value = ratio_pct(numer, denom) if denom else Decimal(0)
        passed = compare(value, row.comparator, row.threshold_value) if denom else False
        verdict = Verdict(
            matched=True,
            threshold_id=row.id,
            judge_type=row.judge_type,
            comparator=row.comparator,
            threshold_value=row.threshold_value,
            calculated_value=value,
            passed=passed,
            risk_status=None,
        )
        res = await _persist_result(
            session,
            tenant_id=tenant_id,
            code=LANGUAGE,
            eval_year=eval_year,
            numerator=numer,
            denominator=denom,
            verdict=verdict,
            action="RECALC_LANGUAGE",
            applicant_type=applicant_type,
            actor_user_id=actor_user_id,
        )
        results.append(res)
    return results
