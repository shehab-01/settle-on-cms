"""IEQAS v2.3 results: track verdict and indicators 소명 전/후 (WO-11, WO §7 지표 종합·각 지표 상세).

GET  /ieqas/verdict              — stored verdict (calculated first if the school has none yet)
POST /ieqas/recalculate          — recalculate now and return the verdict
GET  /ieqas/indicators           — stored before/after summary per indicator
GET  /ieqas/indicators/{key}     — one indicator with row-level reasons (calculated on demand)

Keys are the core's (illegal_stay, dropout, tuition, law_edu, lang_new, lang_enrolled, video30).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import eval_year_for
from api.deps import get_current_tenant_id
from api.services import ieqas_recalc
from api.services.ieqas_vocab import VocabError, core_indicator
from database import get_db
from ieqas.calc.verdict import LABELS
from ieqas.domain import Indicator
from ieqas.pipeline import ORDER, outcome_body
from models import IndicatorResult, Tenant, VerdictResult

router = APIRouter(prefix="/ieqas", tags=["ieqas"])


def _num(value) -> str | None:
    if value is None:
        return None
    return format(value.normalize() if value == value.to_integral() else value, "f")


def _stage(r: IndicatorResult) -> dict:
    d = r.detail or {}
    return {"stage": r.stage, "status": r.status, "ratio": _num(r.calculated_value), "numerator": _num(r.numerator),
            "denominator": _num(r.denominator), "judgment": r.judgment, "threshold": r.threshold_text,
            "margin": d.get("margin"), "unit": d.get("unit"), "cells": d.get("cells", {}),
            "warnings": d.get("warnings", []), "detail": d.get("detail", {})}


def _verdict_body(v: VerdictResult) -> dict:
    return {"eval_year": v.eval_year, "track": v.track, "verdict": v.verdict, "detail": v.detail,
            "computed_at": v.computed_at}


async def _tenant(session: AsyncSession, tenant_id) -> Tenant:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "학교를 찾을 수 없습니다")
    return tenant


async def _stored_verdict(session: AsyncSession, tenant: Tenant) -> VerdictResult | None:
    return await session.scalar(select(VerdictResult).where(
        VerdictResult.tenant_id == tenant.id,
        VerdictResult.course_type == tenant.course_type,
        VerdictResult.eval_year == eval_year_for(tenant),
    ))


async def _ensure_verdict(session: AsyncSession, tenant: Tenant) -> VerdictResult:
    verdict = await _stored_verdict(session, tenant)
    if verdict is None:
        await ieqas_recalc.recalculate(session, tenant)
        verdict = await _stored_verdict(session, tenant)
    return verdict


@router.get("/verdict")
async def get_verdict(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)):
    tenant = await _tenant(session, tenant_id)
    return _verdict_body(await _ensure_verdict(session, tenant))


@router.post("/recalculate")
async def post_recalculate(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)):
    tenant = await _tenant(session, tenant_id)
    await ieqas_recalc.recalculate(session, tenant)
    verdict = await _stored_verdict(session, tenant)
    await session.refresh(verdict)
    return _verdict_body(verdict)


@router.get("/indicators")
async def list_indicators(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)):
    tenant = await _tenant(session, tenant_id)
    await _ensure_verdict(session, tenant)
    rows = (await session.scalars(select(IndicatorResult).where(
        IndicatorResult.tenant_id == tenant.id,
        IndicatorResult.course_type == tenant.course_type,
        IndicatorResult.eval_year == eval_year_for(tenant),
        IndicatorResult.stage.is_not(None),
    ))).all()
    grouped: dict[Indicator, dict[str, IndicatorResult]] = {}
    for r in rows:
        try:
            key = core_indicator(r.indicator_code, r.applicant_type)
        except VocabError:
            continue
        grouped.setdefault(key, {})[r.stage] = r
    out = []
    for key in sorted(grouped, key=ORDER.index):
        stages = grouped[key]
        out.append({
            "indicator": str(key), "label": LABELS.get(key, str(key)),
            "before": _stage(stages["before"]) if "before" in stages else None,
            "after": _stage(stages["after"]) if "after" in stages else None,
            "computed_at": next(iter(stages.values())).calculated_at,
        })
    return out


@router.get("/indicators/{indicator}")
async def indicator_detail(
    indicator: str, session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)
):
    if indicator not in set(Indicator):
        raise HTTPException(404, "지표를 찾을 수 없습니다")
    tenant = await _tenant(session, tenant_id)
    calc = await ieqas_recalc.compute(session, tenant)
    outcome = calc.outcomes.get(Indicator(indicator))
    if outcome is None:
        raise HTTPException(404, "이 트랙에는 없는 지표입니다")
    return outcome_body(indicator, outcome)
