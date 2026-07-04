"""Certification summary, recalc-all, and tenant data reset.

- recalc_all: re-run every indicator for a tenant in one call (each in its own
  savepoint so one failure doesn't abort the rest).
- certification_summary: the "are we certified?" verdict — mandatory illegal-stay
  prerequisite + 3-of-4 core, applying language's NEW & ENROLLED.
- reset_tenant_data: wipe uploaded + computed data for a tenant (dev/demo tool),
  keeping the tenant baseline and the rulebook (indicators/thresholds/rules).
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.services.recalc import (
    recalc_dropout,
    recalc_illegal_stay,
    recalc_language,
    recalc_law_education,
    recalc_tuition,
)
from models.domain import Student
from models.foundation import AuditLog, Tenant
from models.operations import UploadBatch
from models.rule_engine import IndicatorResult

ILLEGAL_STAY = "ILLEGAL_STAY"
DROPOUT_RATE = "DROPOUT_RATE"
KOREAN_LAW_EDU = "KOREAN_LAW_EDU"
TUITION_BURDEN = "TUITION_BURDEN"
LANGUAGE = "LANGUAGE"

CORE_REQUIRED = 3  # 3-of-4 core indicators must pass

_RECALCS = [
    (ILLEGAL_STAY, recalc_illegal_stay),
    (DROPOUT_RATE, recalc_dropout),
    (KOREAN_LAW_EDU, recalc_law_education),
    (TUITION_BURDEN, recalc_tuition),
    (LANGUAGE, recalc_language),
]


def _num(x):
    d = Decimal(x)
    return int(d) if d == d.to_integral_value() else float(d)


async def recalc_all(
    session: AsyncSession, *, tenant_id, eval_year: int, actor_user_id=None
) -> list[dict]:
    out: list[dict] = []
    for code, fn in _RECALCS:
        try:
            async with session.begin_nested():
                await fn(
                    session,
                    tenant_id=tenant_id,
                    eval_year=eval_year,
                    actor_user_id=actor_user_id,
                )
            out.append({"indicator": code, "ok": True})
        except Exception as exc:  # noqa: BLE001
            out.append({"indicator": code, "ok": False, "error": str(exc)})
    return out


async def certification_summary(
    session: AsyncSession, *, tenant_id, eval_year: int
) -> dict:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise ValueError(f"tenant {tenant_id} not found")

    rows = (
        await session.execute(
            select(IndicatorResult).where(
                IndicatorResult.tenant_id == tenant_id,
                IndicatorResult.eval_year == eval_year,
            )
        )
    ).scalars().all()
    by_key = {(r.indicator_code, r.applicant_type): r for r in rows}

    def indi(code, applicant_type=None):
        r = by_key.get((code, applicant_type))
        if r is None:
            return None
        return {
            "passed": r.passed,
            "value": str(r.calculated_value),
            "numerator": _num(r.numerator) if r.numerator is not None else None,
            "denominator": _num(r.denominator) if r.denominator is not None else None,
            "risk_status": r.risk_status,
        }

    illegal = indi(ILLEGAL_STAY)
    dropout = indi(DROPOUT_RATE)
    lawedu = indi(KOREAN_LAW_EDU)
    tuition = indi(TUITION_BURDEN)
    lang_new = indi(LANGUAGE, "NEW")
    lang_enr = indi(LANGUAGE, "ENROLLED")
    language_passed = bool(
        lang_new and lang_enr and lang_new["passed"] and lang_enr["passed"]
    )

    mandatory_passed = bool(illegal and illegal["passed"])

    core_flags = {
        "dropout": bool(dropout and dropout["passed"]),
        "tuition": bool(tuition and tuition["passed"]),
        "law_education": bool(lawedu and lawedu["passed"]),
        "language": language_passed,
    }
    core_passed_count = sum(1 for v in core_flags.values() if v)
    core_ok = core_passed_count >= CORE_REQUIRED
    certified = mandatory_passed and core_ok

    return {
        "tenant": tenant.slug,
        "eval_year": eval_year,
        "certified": certified,
        "mandatory": {
            "illegal_stay": illegal,
            "passed": mandatory_passed,
        },
        "core": {
            "dropout": dropout,
            "tuition": tuition,
            "law_education": lawedu,
            "language": {
                "passed": language_passed,
                "new": lang_new,
                "enrolled": lang_enr,
            },
            "passed_flags": core_flags,
            "passed_count": core_passed_count,
            "required": CORE_REQUIRED,
            "ok": core_ok,
        },
    }


async def reset_tenant_data(session: AsyncSession, *, tenant_id) -> dict:
    """Delete uploaded + computed data for a tenant. Deleting students cascades
    (ON DELETE CASCADE) to visa/topik/tuition/law-ed/dropout/illegal-stay rows.
    Keeps the tenant baseline and the rulebook. Dev/demo tool.
    """
    students = (
        await session.execute(delete(Student).where(Student.tenant_id == tenant_id))
    ).rowcount
    results = (
        await session.execute(
            delete(IndicatorResult).where(IndicatorResult.tenant_id == tenant_id)
        )
    ).rowcount
    batches = (
        await session.execute(
            delete(UploadBatch).where(UploadBatch.tenant_id == tenant_id)
        )
    ).rowcount
    audits = (
        await session.execute(
            delete(AuditLog).where(AuditLog.tenant_id == tenant_id)
        )
    ).rowcount
    return {
        "students": students,          # child domain rows cascade-deleted with these
        "indicator_results": results,
        "upload_batches": batches,
        "audit_logs": audits,
    }
