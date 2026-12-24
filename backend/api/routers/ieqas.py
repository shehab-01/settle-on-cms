"""IEQAS v2.3 results: track verdict and indicators 소명 전/후 (WO-11, WO §7 지표 종합·각 지표 상세).

GET  /ieqas/verdict              — stored verdict (calculated first if the school has none yet)
GET  /ieqas/verdict?track=…      — X-04 트랙별 종합 판정 tab: the verdict and indicators on that track;
                                   another track than the school's is calculated on the fly, not stored
POST /ieqas/recalculate          — recalculate now and return the verdict
GET  /ieqas/indicators           — stored before/after summary per indicator
GET  /ieqas/indicators/{key}     — one indicator with row-level reasons (calculated on demand)
PUT  /ieqas/indicators/{key}/review — 대학 검토 값 for one stage (X-05; empty value clears it); returns the
                                       same body as GET /ieqas/indicators/{key}

Each stage carries ``review``: the 대학 검토 값 and whether it matches (TRUE 여부), or None.

Keys are the core's (illegal_stay, dropout, tuition, law_edu, lang_new, lang_enrolled, video30).
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import eval_year_for
from api.deps import get_current_tenant_id, require_active
from api.services import ieqas_claims, ieqas_recalc, ieqas_review
from api.services.ieqas_vocab import VocabError, core_indicator
from database import get_db
from ieqas.calc.language import english_scores
from ieqas.calc.verdict import LABELS
from ieqas.domain import Indicator
from ieqas.pipeline import ORDER, jsonable, outcome_body, stage_dict
from models import IndicatorResult, Tenant, User, VerdictResult

router = APIRouter(prefix="/ieqas", tags=["ieqas"])


def _num(value) -> str | None:
    if value is None:
        return None
    return format(value.normalize() if value == value.to_integral() else value, "f")


def _stage(r: IndicatorResult, review=None) -> dict:
    d = r.detail or {}
    return {"stage": r.stage, "status": r.status, "ratio": _num(r.calculated_value), "numerator": _num(r.numerator),
            "denominator": _num(r.denominator), "judgment": r.judgment, "threshold": r.threshold_text,
            "margin": d.get("margin"), "unit": d.get("unit"), "cells": d.get("cells", {}),
            "warnings": d.get("warnings", []), "detail": d.get("detail", {}),
            "review": ieqas_review.body(review, r.calculated_value)}


def _with_reviews(body: dict, key: str, reviews: dict) -> dict:
    """Add ``review`` to the before/after stages of a calculated indicator body."""
    for stage in ieqas_review.STAGES:
        if body.get(stage) is not None:
            body[stage]["review"] = ieqas_review.body(reviews.get((key, stage)), body[stage].get("ratio"))
    return body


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
async def get_verdict(
    track: Literal["new", "monitoring", "survey"] | None = Query(None),
    session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id),
):
    tenant = await _tenant(session, tenant_id)
    if track is None:
        return _verdict_body(await _ensure_verdict(session, tenant))
    if track == tenant.track:
        body = _verdict_body(await _ensure_verdict(session, tenant))
        return {**body, "preview": False, "indicators": await _stored_indicators(session, tenant)}
    calc = await ieqas_recalc.compute(session, tenant, track=track)
    reviews = await ieqas_review.load(session, tenant)
    indicators = []
    for key in ORDER:
        outcome = calc.outcomes.get(key)
        if outcome is None:
            continue
        indicators.append(_with_reviews({
            "indicator": str(key), "label": LABELS.get(key, str(key)),
            "before": stage_dict(outcome.before), "after": stage_dict(outcome.after),
        }, str(key), reviews))
    return {"eval_year": eval_year_for(tenant), "track": track, "verdict": calc.verdict.verdict,
            "detail": jsonable(calc.verdict.as_detail()), "computed_at": None, "preview": True,
            "indicators": indicators}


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
    return await _stored_indicators(session, tenant)


async def _stored_indicators(session: AsyncSession, tenant: Tenant) -> list[dict]:
    reviews = await ieqas_review.load(session, tenant)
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
            "before": _stage(stages["before"], reviews.get((str(key), "before"))) if "before" in stages else None,
            "after": _stage(stages["after"], reviews.get((str(key), "after"))) if "after" in stages else None,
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
    return await _detail_body(session, tenant, indicator, outcome)


async def _detail_body(session: AsyncSession, tenant: Tenant, indicator: str, outcome) -> dict:
    """The indicator screen's body: the outcome, each stage's 대학 검토 값 and the 명단 students' form (1) values.
    GET /ieqas/indicators/{key} and the review save both return it, so the screen can show either as is."""
    body = _with_reviews(outcome_body(indicator, outcome), indicator,
                         await ieqas_review.load(session, tenant, indicator))
    body["students"] = await _student_info(session, tenant, body)
    if indicator in ieqas_claims.LANG_INDICATORS:
        rules = await ieqas_recalc.load_ruleset(session, tenant)
        body["english_scores"] = english_scores(ieqas_recalc.context_for(tenant, rules))
    return body


async def _student_info(session: AsyncSession, tenant: Tenant, body: dict) -> dict[str, dict]:
    """Name, nationality, 학과 … of the students the detail's 명단 rows mention (form 1 values)."""
    nos = {r["student_no"] for key in ("rows", "attendance") for r in body.get(key) or []}
    if not nos:
        return {}
    students = await ieqas_recalc.load_students(session, tenant)
    return {no: {"name": s.name, "nationality": s.nationality, "department": s.department,
                 "field_group": s.field_group, "program_level": s.program_level, "admission_term": s.admission_term,
                 "entry_track": s.entry_track, "enrollment_status": s.enrollment_status}
            for no, s in students.items() if no in nos}


class ReviewBody(BaseModel):
    stage: Literal["before", "after"]
    value: str | int | float | None = None  # empty clears the value
    note: str | None = Field(None, max_length=2000)


@router.put("/indicators/{indicator}/review")
async def put_review(
    indicator: str, body: ReviewBody, session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active),
):
    if indicator not in ieqas_review.INDICATORS:
        raise HTTPException(404, "대학 검토 값을 입력할 수 없는 지표입니다")
    tenant = await _tenant(session, tenant_id)
    calc = await ieqas_recalc.compute(session, tenant)  # a review value is not an input: no recalculation
    outcome = calc.outcomes.get(Indicator(indicator))
    if outcome is None:
        raise HTTPException(404, "이 트랙에는 없는 지표입니다")
    try:
        await ieqas_review.put(session, tenant, indicator, body.stage, body.value, body.note, user)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return await _detail_body(session, tenant, indicator, outcome)
