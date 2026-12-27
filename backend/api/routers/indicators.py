"""Certification indicators: summary, trends and the results by year.

GET  /indicators/summary           — the v2.2 "are we certified?" summary (no screen reads it).
GET  /indicators/history/years     — 인증이력 연도별 결과.
GET  /indicators/history/verdicts  — 연도별 종합 판정 이력 of the 종합 판정 screen (WO-Y11).
GET  /indicators/trends            — per-indicator values by year (the 추이 charts).
POST /indicators/history/import    — 지난 연도 결과 입력: results of years before SettleOn (WO-R8).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from api.services import past_results
from api.services.past_results import TRACK_LABEL, VERDICT_BADGE
from api.services.summary import certification_summary
from database import get_db
from ieqas.domain import Stage
from models.foundation import AuditLog, Tenant, User
from models.ieqas import VerdictResult
from models.rule_engine import IndicatorResult

router = APIRouter(prefix="/indicators", tags=["indicators"])

from api.config import tenant_eval_year
from api.services.years import not_in_history, on_draft


@router.get("/summary")
async def get_summary(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    eval_year = await tenant_eval_year(session, tenant_id)
    return await certification_summary(session, tenant_id=tenant_id, eval_year=eval_year)


class HistYearRow(BaseModel):
    year: str
    title: str
    sub: str
    badge_label: str
    badge_tone: str  # green | amber | red | slate


@router.get("/history/years", response_model=list[HistYearRow])
async def indicator_history_years(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[HistYearRow]:
    """연도별 인증 결과, newest first. A year with a v2.3 track verdict shows that verdict; a past year with
    only typed results (/history/import) shows them as typed, without judging them again (WO-Y11)."""
    tenant = await session.get(Tenant, tenant_id)
    verdicts = {
        v.eval_year: v
        for v in (
            await session.execute(
                select(VerdictResult).where(
                    VerdictResult.tenant_id == tenant_id,
                    VerdictResult.course_type == tenant.course_type,
                )
            )
        ).scalars()
    }
    typed = await past_results.results(session, tenant_id)
    for y in await not_in_history(session, tenant):
        verdicts.pop(y, None)
    years = sorted(set(verdicts) | set(typed), reverse=True)

    out: list[HistYearRow] = []
    for y in years:
        if y in verdicts:
            row = _verdict_row(verdicts[y])
            if y == tenant.eval_year and on_draft(session):
                row.badge_label, row.badge_tone = "초안", "slate"
            out.append(row)
            continue
        entry = typed[y]
        passed = {True: " 충족", False: " 미달", None: ""}
        out.append(HistYearRow(
            year=str(y),
            title=" · ".join(x for x in (TRACK_LABEL.get(entry["track"]), entry["verdict"]) if x) or "판정 입력 없음",
            sub=" · ".join(f"{v['label']} {v['value']:g}%{passed[v['passed']]}" for v in entry["values"]),
            badge_label=past_results.ONLY_RESULTS, badge_tone="slate"))
    return out


_ITEM_STATE = {"good": "충족", "bad": "미충족", "missing": "미입력", "excluded": "해당 없음", "pending": "입력 대기"}
_ITEM_SHORT = {
    "illegal_stay": "불법체류", "dropout": "중도탈락", "tuition": "등록금", "law_edu": "법령",
    "lang_new": "언어 신입", "lang_enrolled": "언어 재학", "video30": "단순동영상",
}


def _verdict_row(v: VerdictResult) -> HistYearRow:
    """One 인증이력 row from the stored v2.3 track verdict: its label, and each indicator's 소명 후 value."""
    d = v.detail or {}
    counts = d.get("counts") or {}
    if v.track == "monitoring":
        head = f"핵심 {counts.get('good', 0)}/{counts.get('of', 4)} 충족"
    elif v.track == "survey":
        head = f"부실 {counts.get('poor', 0)}/{counts.get('of', 5)}"
    else:
        head = None
    title = " · ".join(x for x in (TRACK_LABEL.get(v.track, v.track), head, d.get("label")) if x)
    parts = []
    for item in [d.get("basic"), *(d.get("items") or [])]:
        if not item or item.get("key") not in _ITEM_SHORT:  # skips the combined 언어 rows
            continue
        value = f" {item['after']}%" if item.get("after") is not None else ""
        parts.append(f"{_ITEM_SHORT[item['key']]}{value} {_ITEM_STATE.get(item.get('state'), item.get('state'))}")
    label, tone = VERDICT_BADGE.get(v.verdict, (v.verdict, "slate"))
    return HistYearRow(year=str(v.eval_year), title=title, sub=" · ".join(parts), badge_label=label, badge_tone=tone)


@router.get("/trends")
async def indicator_trends(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> dict[str, list[dict]]:
    """{ "DROPOUT_RATE": [{label,value,passed}, ...], "LANGUAGE_NEW": [...], ... }
    keyed by indicator_code (language split into LANGUAGE_NEW / LANGUAGE_ENROLLED),
    ordered by year. A year's v2.3 소명 후 row wins over its yearly row (stage NULL: imported past
    years, and the v2.2 recalc that the old visa upload still runs)."""
    rows = (
        await session.execute(
            select(
                IndicatorResult.indicator_code,
                IndicatorResult.applicant_type,
                IndicatorResult.eval_year,
                IndicatorResult.calculated_value,
                IndicatorResult.passed,
                IndicatorResult.stage,
            )
            .where(
                IndicatorResult.tenant_id == tenant_id,
                or_(IndicatorResult.stage.is_(None), IndicatorResult.stage == str(Stage.AFTER)),
            )
            .order_by(IndicatorResult.eval_year)
        )
    ).all()

    left_out = await not_in_history(session, await session.get(Tenant, tenant_id))
    picked: dict[tuple[str, int], tuple] = {}
    for code, applicant_type, year, value, passed, stage in rows:
        if stage is not None and year in left_out:
            continue
        key = code if not applicant_type else f"{code}_{applicant_type}"
        if stage is None and (key, year) in picked:
            continue
        picked[(key, year)] = (value, passed)

    series: dict[str, list[dict]] = {}
    for (key, year), (value, passed) in sorted(picked.items(), key=lambda kv: kv[0][1]):
        series.setdefault(key, []).append(
            {
                "label": str(year),
                "value": float(value) if value is not None else None,
                "passed": passed,
            }
        )
    return series


@router.get("/history/verdicts")
async def indicator_history_verdicts(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[dict]:
    """연도별 종합 판정 이력 of the 종합 판정 screen (WO-Y11), newest first."""
    return await past_results.verdict_history(session, tenant_id)


@router.post("/history/import")
async def import_history(
    file: list[UploadFile] = File(...),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
):
    """지난 연도 결과 입력 (WO-R8): the results of years before SettleOn, from one or more Excel files. Only years before
    the current one, not closed and without uploaded data. An unreadable file stops all of them."""
    try:
        out = await past_results.save(session, tenant_id, [(f.filename or "파일", await f.read()) for f in file])
    except past_results.FileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if out["imported"]:
        session.add(AuditLog(
            tenant_id=tenant_id, actor_user_id=user.id, action="HISTORY_IMPORT", target_type="indicator_results",
            meta={"imported": out["imported"], "errors": len(out["errors"]), "years": [y["year"] for y in out["years"]]}))
    return out
