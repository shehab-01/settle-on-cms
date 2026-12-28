"""정량지표 보고서 .docx (work order v1.1, WO-21~29), for the 평가연도 being worked on.

GET  /ieqas/reports?track=…       — what blocks it, the typed texts, and the files made before
POST /ieqas/reports               — make one: {"track", "with_cover"} (409 while something blocks it)
GET  /ieqas/reports/{id}/file     — download a file of the 이력 again
PUT  /ieqas/report-inputs/{track} — the cells the staff write themselves: {"values": {"video30_rule": "…"}}

모니터링 and 실태조사 only; 신규인증 waits for its form.
"""

from __future__ import annotations

import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from api.deps import get_current_tenant_id, require_active
from api.services import reports
from api.services.reports import ReportError
from database import get_db
from ieqas.rules.loader import TRACK_KO
from models import AuditLog, ReportFile, Tenant, User

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

router = APIRouter(prefix="/ieqas", tags=["reports"])


class MakeReport(BaseModel):
    track: str
    with_cover: bool = True


class ReportInputs(BaseModel):
    values: dict[str, str]


def _audit(user: User, action: str, tenant: Tenant, summary: str, after: dict) -> AuditLog:
    return AuditLog(tenant_id=tenant.id, actor_user_id=user.id, action=action, target_type="report",
                    target_id=str(tenant.eval_year), meta={"summary": summary, "eval_year": tenant.eval_year,
                                                           "before": None, "after": after})


@router.get("/reports")
async def get_reports(track: str, session: AsyncSession = Depends(get_db),
                      tenant_id=Depends(get_current_tenant_id)) -> dict:
    try:
        return await reports.overview(session, await session.get(Tenant, tenant_id), track)
    except ReportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/reports")
async def make_report(body: MakeReport, session: AsyncSession = Depends(get_db),
                      tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await session.get(Tenant, tenant_id)
    try:
        made = await reports.make(session, tenant, body.track, body.with_cover, user)
    except ReportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    session.add(_audit(user, "REPORT_CREATE", tenant,
                       f"보고서 만들기: {made['year']} {TRACK_KO[body.track]}{' 초안' if made['draft'] else ''}",
                       {k: made[k] for k in ("id", "file_name", "track", "draft", "with_cover", "rule_year")}))
    await session.commit()  # get_db commits after the response is sent: the screen downloads it at once
    return made


@router.get("/reports/{report_id}/file")
async def download_report(report_id: uuid.UUID, session: AsyncSession = Depends(get_db),
                          tenant_id=Depends(get_current_tenant_id)) -> Response:
    f = await session.scalar(select(ReportFile).options(undefer(ReportFile.content)).where(
        ReportFile.id == report_id, ReportFile.tenant_id == tenant_id))
    if f is None:
        raise HTTPException(status_code=404, detail="보고서 파일을 찾을 수 없습니다")
    return Response(f.content, media_type=DOCX, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f.file_name)}"})


@router.put("/report-inputs/{track}")
async def put_report_inputs(track: str, body: ReportInputs, session: AsyncSession = Depends(get_db),
                            tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await session.get(Tenant, tenant_id)
    try:
        saved = await reports.save_inputs(session, tenant, track, body.values, user)
    except ReportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.add(_audit(user, "REPORT_INPUT", tenant, f"보고서 입력 칸 저장: {TRACK_KO[track]}", saved))
    await session.commit()
    return saved
