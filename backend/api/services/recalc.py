"""Recalculation: read a tenant's numbers -> engine -> upsert indicator_results
-> audit. One function per indicator; a shared _persist_result does the upsert.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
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
        )
    )


async def _tenant_or_raise(session: AsyncSession, tenant_id) -> Tenant:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise ValueError(f"tenant {tenant_id} not found")
    return tenant


async def recalc_illegal_stay(
    session: AsyncSession, *, tenant_id, eval_year: int, actor_user_id=None
) -> IndicatorResult:
    tenant = await _tenant_or_raise(session, tenant_id)
    illegal = int(
        await session.scalar(
            select(func.count())
            .select_from(IllegalStayConfirmation)
            .where(IllegalStayConfirmation.tenant_id == tenant_id)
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
    dropouts = int(
        await session.scalar(
            select(func.count())
            .select_from(DropoutRecord)
            .where(DropoutRecord.tenant_id == tenant_id)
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
    completed = int(
        await session.scalar(
            select(func.count())
            .select_from(LawEducationCompletion)
            .where(
                LawEducationCompletion.tenant_id == tenant_id,
                LawEducationCompletion.completed.is_(True),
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

    cnt, net_sum = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(
                    func.sum(
                        TuitionRecord.tuition_paid
                        - func.coalesce(TuitionRecord.scholarship, 0)
                    ),
                    0,
                ),
            ).where(TuitionRecord.tenant_id == tenant_id)
        )
    ).one()
    if not cnt:
        raise ValueError("no tuition records for tenant — upload tuition first")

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


async def _topik_counts(
    session: AsyncSession, tenant_id, applicant_type: str, req_level: int
) -> tuple[int, int]:
    denom = int(
        await session.scalar(
            select(func.count())
            .select_from(TopikScore)
            .where(
                TopikScore.tenant_id == tenant_id,
                TopikScore.applicant_type == applicant_type,
            )
        )
        or 0
    )
    numer = int(
        await session.scalar(
            select(func.count())
            .select_from(TopikScore)
            .where(
                TopikScore.tenant_id == tenant_id,
                TopikScore.applicant_type == applicant_type,
                TopikScore.topik_level >= req_level,
            )
        )
        or 0
    )
    return numer, denom


async def recalc_language(
    session: AsyncSession, *, tenant_id, eval_year: int, actor_user_id=None
) -> list[IndicatorResult]:
    """Language proficiency: two sub-rates (NEW, ENROLLED), each stored as its own
    indicator_results row (applicant_type). Overall LANGUAGE pass = both pass (+
    grad-requirement policy) — that AND is computed by the summary endpoint.

    For each applicant_type: resolve the threshold (which carries required_grade +
    the completion-rate bar), then rate = (TOPIK records meeting the grade) /
    (TOPIK records of that type) x 100.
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
        numer, denom = await _topik_counts(session, tenant_id, applicant_type, req_level)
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
