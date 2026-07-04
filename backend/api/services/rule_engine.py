"""Judgment engine — DB-driven, shared across all quantitative indicators.

`evaluate_ratio_indicator` resolves the one matching threshold row and judges a
numerator/denominator against it. Differences between indicators are data rows.

Numerator/denominator carry the indicator's own quantities:
  * count indicators (illegal-stay, dropout, law-ed): numerator = event/complete
    count, denominator = enrolled baseline.
  * tuition burden: numerator = avg net tuition (foreign), denominator = avg net
    tuition (domestic).
`bucket_count` selects the enrollment-size threshold tier; it defaults to
`denominator` (correct when they're the same, e.g. the count indicators) and is
passed separately for tuition (whose tiers don't vary by size).

Illegal-stay layers a 3-level risk classification on top; verified by
scripts/verify_illegal_stay.py (keep green across refactors).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional, Union

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.rule_engine import IndicatorThreshold, RiskStatusRule

Number = Union[int, Decimal]

# Indicator codes
ILLEGAL_STAY = "ILLEGAL_STAY"
DROPOUT_RATE = "DROPOUT_RATE"
TUITION_BURDEN = "TUITION_BURDEN"


def compare(value: Decimal, comparator: str, target: Decimal) -> bool:
    if comparator == "LT":
        return value < target
    if comparator == "LTE":
        return value <= target
    if comparator == "GT":
        return value > target
    if comparator == "GTE":
        return value >= target
    raise ValueError(f"Unknown comparator: {comparator}")


def ratio_pct(numerator: Number, denominator: Number) -> Decimal:
    if denominator == 0:
        return Decimal(0)
    return (Decimal(numerator) / Decimal(denominator)) * Decimal(100)


@dataclass
class Verdict:
    matched: bool
    threshold_id: Optional[uuid.UUID] = None
    judge_type: Optional[str] = None
    comparator: Optional[str] = None
    threshold_value: Optional[Decimal] = None
    calculated_value: Optional[Decimal] = None
    passed: Optional[bool] = None
    risk_status: Optional[str] = None


async def resolve_threshold(
    session: AsyncSession,
    *,
    code: str,
    cert: str,
    school: str,
    count: Number,
    eval_year: int,
    region: Optional[str] = None,
    applicant_type: Optional[str] = None,
) -> Optional[IndicatorThreshold]:
    stmt = select(IndicatorThreshold).where(
        IndicatorThreshold.indicator_code == code,
        IndicatorThreshold.certification_status == cert,
        IndicatorThreshold.school_type == school,
        IndicatorThreshold.min_students <= count,
        or_(
            IndicatorThreshold.max_students.is_(None),
            IndicatorThreshold.max_students > count,
        ),
        IndicatorThreshold.effective_year <= eval_year,
    )
    stmt = stmt.where(
        IndicatorThreshold.region == region
        if region is not None
        else IndicatorThreshold.region.is_(None)
    )
    stmt = stmt.where(
        IndicatorThreshold.applicant_type == applicant_type
        if applicant_type is not None
        else IndicatorThreshold.applicant_type.is_(None)
    )
    stmt = stmt.order_by(IndicatorThreshold.effective_year.desc()).limit(1)
    return (await session.execute(stmt)).scalars().first()


async def evaluate_ratio_indicator(
    session: AsyncSession,
    *,
    code: str,
    cert: str,
    school: str,
    numerator: Number,
    denominator: Number,
    eval_year: int,
    bucket_count: Optional[Number] = None,
    region: Optional[str] = None,
    applicant_type: Optional[str] = None,
) -> Verdict:
    count = bucket_count if bucket_count is not None else denominator
    row = await resolve_threshold(
        session,
        code=code,
        cert=cert,
        school=school,
        count=count,
        eval_year=eval_year,
        region=region,
        applicant_type=applicant_type,
    )
    if row is None:
        return Verdict(matched=False)

    if row.judge_type == "RATIO" and denominator == 0:
        raise ValueError(f"denominator cannot be zero for a RATIO threshold ({code})")

    value = (
        Decimal(numerator)
        if row.judge_type == "COUNT"
        else ratio_pct(numerator, denominator)
    )
    passed = compare(value, row.comparator, row.threshold_value)
    return Verdict(
        matched=True,
        threshold_id=row.id,
        judge_type=row.judge_type,
        comparator=row.comparator,
        threshold_value=row.threshold_value,
        calculated_value=value,
        passed=passed,
        risk_status=None,
    )


# --- Illegal-stay: ratio judgment + 3-level risk classification -------------- #

async def classify_risk(
    session: AsyncSession,
    *,
    illegal: int,
    count: int,
    passed: bool,
    school: str,
    eval_year: int,
) -> str:
    ratio = ratio_pct(illegal, count)
    stmt = (
        select(RiskStatusRule)
        .where(
            RiskStatusRule.indicator_code == ILLEGAL_STAY,
            RiskStatusRule.status_code == "INVESTIGATION_RISK",
            or_(
                RiskStatusRule.school_type.is_(None),
                RiskStatusRule.school_type == school,
            ),
            RiskStatusRule.effective_year <= eval_year,
        )
        .order_by(RiskStatusRule.threshold_value.desc())
    )
    for rule in (await session.execute(stmt)).scalars().all():
        in_bucket = (rule.min_students is None or count >= rule.min_students) and (
            rule.max_students is None or count < rule.max_students
        )
        if in_bucket and compare(ratio, rule.comparator, rule.threshold_value):
            return rule.status_code
    if not passed:
        return "CERTIFICATION_RISK"
    return "NORMAL"


async def evaluate_illegal_stay(
    session: AsyncSession,
    *,
    cert: str,
    school: str,
    enrolled: int,
    illegal: int,
    eval_year: int,
) -> Verdict:
    verdict = await evaluate_ratio_indicator(
        session,
        code=ILLEGAL_STAY,
        cert=cert,
        school=school,
        numerator=illegal,
        denominator=enrolled,
        eval_year=eval_year,
    )
    if not verdict.matched:
        return verdict
    verdict.risk_status = await classify_risk(
        session,
        illegal=illegal,
        count=enrolled,
        passed=verdict.passed,
        school=school,
        eval_year=eval_year,
    )
    return verdict
