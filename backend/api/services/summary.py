"""Certification summary, recalc-all, and tenant data reset.

- recalc_all: re-run every indicator for a tenant in one call (each in its own
  savepoint so one failure doesn't abort the rest).
- certification_summary: the "are we certified?" verdict — mandatory illegal-stay
  prerequisite + 3-of-4 core, applying language's NEW & ENROLLED. Includes the
  편람 완화 기준: 중도탈락률 통과 시 불법체류율 3% 미만(재적 200명 미만 시 4%)이면
  기본요건 통과 (RELAXED threshold rows).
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
from api.services.rule_engine import compare, ratio_pct, resolve_threshold
from models.domain import Student
from models.foundation import AuditLog, Tenant
from models.operations import UploadBatch
from models.rule_engine import IndicatorResult, IndicatorThreshold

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


# --- label formatting for the indicator dashboards --------------------------- #

SCHOOL_KR = {"4YEAR": "4년제", "COLLEGE": "전문대", "GRAD_SCHOOL": "대학원대학"}
REGION_KR = {"METRO": "수도권", "NON_METRO": "비수도권"}
CMP_KR = {"LT": "미만", "LTE": "이하", "GT": "초과", "GTE": "이상"}


def _trim(d) -> str:
    """Decimal → compact string: 82.00→'82', 6.50→'6.5', 66.67→'66.67'."""
    return f"{Decimal(d):.2f}".rstrip("0").rstrip(".")


def _fmt_value(value, judge_type: str | None) -> str:
    if judge_type == "COUNT":
        return f"{_trim(value)}명"
    return f"{_trim(value)}%"


def _fmt_threshold(t: IndicatorThreshold) -> str:
    unit = "명" if t.judge_type == "COUNT" else "%"
    return f"{_trim(t.threshold_value)}{unit} {CMP_KR.get(t.comparator, '')}".strip()


def _tier(t: IndicatorThreshold) -> str:
    lo = t.min_students or 0
    hi = t.max_students
    if hi is None:
        return f"{lo:,}명 이상" if lo else ""
    if lo == 0:
        return f"{hi:,}명 미만"
    return f"{lo:,}~{hi:,}명"


def _basis(t: IndicatorThreshold) -> str:
    parts = [SCHOOL_KR.get(t.school_type, t.school_type)]
    if t.region:
        parts.append(REGION_KR.get(t.region, t.region))
    tier = _tier(t)
    if tier:
        parts.append(tier)
    return " · ".join(parts)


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
                IndicatorResult.stage.is_(None),  # legacy rows; v2.3 소명 전/후 rows set stage
            )
        )
    ).scalars().all()
    by_key = {(r.indicator_code, r.applicant_type): r for r in rows}

    thr_ids = {r.threshold_id for r in rows if r.threshold_id}
    thresholds: dict = {}
    if thr_ids:
        trows = (
            await session.execute(
                select(IndicatorThreshold).where(IndicatorThreshold.id.in_(thr_ids))
            )
        ).scalars().all()
        thresholds = {t.id: t for t in trows}

    def indi(code, applicant_type=None):
        r = by_key.get((code, applicant_type))
        if r is None:
            return None
        t = thresholds.get(r.threshold_id)
        jt = t.judge_type if t else None
        return {
            "passed": r.passed,
            "value": str(r.calculated_value),
            "numerator": _num(r.numerator) if r.numerator is not None else None,
            "denominator": _num(r.denominator) if r.denominator is not None else None,
            "risk_status": r.risk_status,
            "judge_type": jt,
            "comparator": t.comparator if t else None,
            "threshold_value": str(t.threshold_value) if t else None,
            "value_label": _fmt_value(r.calculated_value, jt),
            "threshold_label": _fmt_threshold(t) if t else None,
            "basis_label": _basis(t) if t else None,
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

    # 편람 완화 기준 (p.18): 중도탈락률 지표 통과 대학은 학위과정 불법체류율이
    # 3% 미만(재적 200명 미만 시 4%)이면 기본요건 통과 가능. Applied here (not in
    # recalc) because it needs the dropout result — the stored illegal-stay row
    # keeps its band verdict; only the mandatory flag is reconciled.
    relaxation = None
    if (
        not mandatory_passed
        and tenant.certification_status == "CERTIFIED"
        and illegal is not None
        and dropout is not None
        and dropout["passed"]
        and illegal["denominator"]
    ):
        relaxed_row = await resolve_threshold(
            session,
            code=ILLEGAL_STAY,
            cert="CERTIFIED",
            school=tenant.school_type,
            count=tenant.enrollment_count,
            eval_year=eval_year,
            applicant_type="RELAXED",
        )
        if relaxed_row is not None:
            ratio = ratio_pct(
                Decimal(str(illegal["numerator"])),
                Decimal(str(illegal["denominator"])),
            )
            if compare(ratio, relaxed_row.comparator, relaxed_row.threshold_value):
                mandatory_passed = True
                relaxation = {
                    "applied": True,
                    "ratio": str(ratio.quantize(Decimal("0.01"))),
                    "threshold_label": _fmt_threshold(relaxed_row),
                    "reason": "중도탈락률 통과 → 불법체류율 완화 기준 적용",
                }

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
        "tenant_context": {
            "school_type": tenant.school_type,
            "region": tenant.region,
            "enrollment_count": tenant.enrollment_count,
            "certification_status": tenant.certification_status,
        },
        "mandatory": {
            "illegal_stay": illegal,
            "passed": mandatory_passed,
            "relaxed": relaxation,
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
