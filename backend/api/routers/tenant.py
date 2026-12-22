"""Tenant baseline (대학 기준 설정) — the Rule Engine anchor.

GET /tenant/config  — current baseline that every judgment resolves against.
PUT /tenant/config  — update the baseline, then recalc every indicator so the
                      whole dashboard reflects the new school_type / cert status /
                      region / enrollment / domestic tuition immediately.

Phase 1-A has no auth; the tenant is the demo resolver (see api/deps).
"""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from api.services.ieqas_recalc import recalculate_quietly
from api.services.summary import certification_summary, recalc_all
from database import get_db
from models.domain import Student
from models.foundation import Tenant, User

router = APIRouter(prefix="/tenant", tags=["tenant"])

from api.config import DEFAULT_EVAL_YEAR, eval_year_for

SCHOOL_TYPES = {"4YEAR", "COLLEGE", "GRAD_SCHOOL"}
CERT_STATUSES = {"CERTIFIED", "NOT_CERTIFIED"}
REGIONS = {"METRO", "NON_METRO"}


class TenantConfig(BaseModel):
    slug: str
    name: str
    school_type: str
    certification_status: str
    region: str
    enrollment_count: int
    domestic_avg_net_tuition: float | None
    # 신입 유학생 수 (직전 2학기+당해 1학기 신·편입) — LANGUAGE(NEW) 분모.
    new_student_count: int | None = None
    # 평가연도 (null → 기본 평가연도).
    eval_year: int | None = None
    student_count: int = 0  # uploaded roster size (for the "채우기" hint; not the denominator)


class TenantConfigUpdate(BaseModel):
    name: str | None = None
    school_type: str | None = None
    certification_status: str | None = None
    region: str | None = None
    enrollment_count: int | None = None
    domestic_avg_net_tuition: float | None = None
    new_student_count: int | None = None
    eval_year: int | None = None


def _to_config(t: Tenant, student_count: int = 0) -> TenantConfig:
    return TenantConfig(
        slug=t.slug,
        name=t.name,
        school_type=t.school_type,
        certification_status=t.certification_status,
        region=t.region,
        enrollment_count=t.enrollment_count,
        domestic_avg_net_tuition=(
            float(t.domestic_avg_net_tuition)
            if t.domestic_avg_net_tuition is not None
            else None
        ),
        new_student_count=t.new_student_count,
        eval_year=t.eval_year if t.eval_year is not None else DEFAULT_EVAL_YEAR,
        student_count=student_count,
    )


async def _student_count(session: AsyncSession, tenant_id) -> int:
    return int(
        await session.scalar(
            select(func.count()).select_from(Student).where(Student.tenant_id == tenant_id)
        )
        or 0
    )


def _validate(field: str, value: str, allowed: set[str]) -> None:
    if value not in allowed:
        raise HTTPException(
            status_code=422,
            detail=f"invalid {field} '{value}' (allowed: {', '.join(sorted(allowed))})",
        )


@router.get("/config", response_model=TenantConfig)
async def get_config(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> TenantConfig:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="tenant not found")
    return _to_config(tenant, await _student_count(session, tenant_id))


@router.put("/config")
async def put_config(
    body: TenantConfigUpdate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
):
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="tenant not found")

    if body.school_type is not None:
        _validate("school_type", body.school_type, SCHOOL_TYPES)
        tenant.school_type = body.school_type
    if body.certification_status is not None:
        _validate("certification_status", body.certification_status, CERT_STATUSES)
        tenant.certification_status = body.certification_status
    if body.region is not None:
        _validate("region", body.region, REGIONS)
        tenant.region = body.region
    if body.name is not None:
        tenant.name = body.name
    if body.enrollment_count is not None:
        if body.enrollment_count < 0:
            raise HTTPException(status_code=422, detail="enrollment_count must be >= 0")
        tenant.enrollment_count = body.enrollment_count
    if body.domestic_avg_net_tuition is not None:
        if body.domestic_avg_net_tuition < 0:
            raise HTTPException(
                status_code=422, detail="domestic_avg_net_tuition must be >= 0"
            )
        tenant.domestic_avg_net_tuition = Decimal(str(body.domestic_avg_net_tuition))
    if body.new_student_count is not None:
        if body.new_student_count < 0:
            raise HTTPException(status_code=422, detail="new_student_count must be >= 0")
        tenant.new_student_count = body.new_student_count
    if body.eval_year is not None:
        if not (2024 <= body.eval_year <= 2100):
            raise HTTPException(status_code=422, detail="eval_year out of range")
        tenant.eval_year = body.eval_year

    await session.flush()

    # Baseline changed -> every indicator's verdict may change. Recalc all (each
    # in its own savepoint; missing data just reports ok:false, not a hard error).
    eval_year = eval_year_for(tenant)
    recalculated = await recalc_all(
        session, tenant_id=tenant_id, eval_year=eval_year, actor_user_id=user.id
    )
    summary = await certification_summary(session, tenant_id=tenant_id, eval_year=eval_year)

    return {
        "config": _to_config(tenant, await _student_count(session, tenant_id)),
        "recalculated": recalculated,
        "summary": summary,
        "ieqas": await recalculate_quietly(session, tenant_id),
    }
