"""제출 파일 준비 (WO-31), for the 평가연도 being worked on.

GET /ieqas/submission?track=…          — the state of 별첨1·2·3 and 우수사례
PUT /ieqas/submission/{track}/checks   — "준비했음" of 별첨2, "제출함" of 우수사례: {"checks": {"evidence": true, "best_practice": false}}
GET /ieqas/submission/{track}/form     — the 재단's blank workbook, as it is (별첨1)
GET /ieqas/submission/{track}/filled   — the same workbook with SettleOn's values and 명단; logged, 409 while an item is open
GET /ieqas/submission/{track}/evidence — the 소명 증빙 as a zip with a 목차 (별첨3); logged, it holds personal data
GET /ieqas/submission/new/proofs       — the files of 정성 실적 자료 as a zip (별첨2 of the 신규인증); logged
GET /ieqas/submission/{track}/best-practice/cover?name_open=true — the 표지 of the 우수사례 보고서, .hwpx
GET /ieqas/submission/{track}/best-practice/values — the values to write it from, .xlsx; nothing about a student
"""

from __future__ import annotations

from typing import IO
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.background import BackgroundTask

from api.deps import get_current_tenant_id, require_active
from api.services import submission
from api.services.reports import ReportError
from database import get_db
from ieqas.rules.loader import TRACK_KO
from models import AuditLog, Tenant, User

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
HWPX = "application/hwp+zip"
CHUNK = 1024 * 1024

router = APIRouter(prefix="/ieqas/submission", tags=["submission"])


class Checks(BaseModel):
    checks: dict[str, bool]


def _named(name: str) -> dict[str, str]:
    return {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"}


def _zip(name: str, content: IO[bytes]) -> StreamingResponse:
    return StreamingResponse(iter(lambda: content.read(CHUNK), b""), media_type="application/zip", headers=_named(name),
                             background=BackgroundTask(content.close))


def _no_form(tenant: Tenant) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{tenant.eval_year} 평가연도의 재단 엑셀 양식이 아직 없습니다")


def _audit(user: User, action: str, tenant: Tenant, summary: str, after: dict) -> AuditLog:
    return AuditLog(tenant_id=tenant.id, actor_user_id=user.id, action=action, target_type="submission",
                    target_id=str(tenant.eval_year), meta={"summary": summary, "eval_year": tenant.eval_year,
                                                           "before": None, "after": after})


@router.get("")
async def get_submission(track: str, session: AsyncSession = Depends(get_db),
                         tenant_id=Depends(get_current_tenant_id)) -> dict:
    try:
        return await submission.overview(session, await session.get(Tenant, tenant_id), track)
    except ReportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.put("/{track}/checks")
async def put_checks(track: str, body: Checks, session: AsyncSession = Depends(get_db),
                     tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await session.get(Tenant, tenant_id)
    try:
        saved = await submission.save_checks(session, tenant, track, body.checks, user)
    except ReportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.add(_audit(user, "SUBMISSION_CHECK", tenant, f"제출 파일 준비 표시: {TRACK_KO[track]}", saved))
    await session.commit()
    return saved


@router.get("/{track}/form")
async def get_form(track: str, session: AsyncSession = Depends(get_db),
                   tenant_id=Depends(get_current_tenant_id)) -> Response:
    tenant = await session.get(Tenant, tenant_id)
    try:
        found = submission.form_of(tenant, track)
    except ReportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if found is None:
        raise _no_form(tenant)
    name, content = found
    return Response(content, media_type=XLSX, headers=_named(name))


@router.get("/{track}/filled")
async def get_filled(track: str, session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id),
                     user: User = Depends(require_active)) -> Response:
    tenant = await session.get(Tenant, tenant_id)
    try:
        found = await submission.filled(session, tenant, track)
    except ReportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if found is None:
        raise _no_form(tenant)
    name, content, rows = found
    session.add(_audit(user, "FILLED_FORM_DOWNLOAD", tenant, f"값을 채운 엑셀 내려받기: {TRACK_KO[track]}",
                       {"file_name": name, "rows": rows}))
    await session.commit()
    return Response(content, media_type=XLSX, headers=_named(name))


@router.get("/{track}/evidence")
async def get_evidence(track: str, session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id),
                       user: User = Depends(require_active)) -> StreamingResponse:
    tenant = await session.get(Tenant, tenant_id)
    try:
        name, content, made = await submission.evidence_zip(session, tenant, track)
    except ReportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    session.add(_audit(user, "CLAIM_EVIDENCE_DOWNLOAD", tenant,
                       f"소명 증빙 묶음 내려받기: {TRACK_KO[track]} · 소명 {made['claims']}건 · 파일 {made['files']}개", made))
    await session.commit()
    return _zip(name, content)


@router.get("/{track}/proofs")
async def get_proofs(track: str, session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id),
                     user: User = Depends(require_active)) -> StreamingResponse:
    tenant = await session.get(Tenant, tenant_id)
    try:
        name, content, made = await submission.proof_zip(session, tenant, track)
    except ReportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    session.add(_audit(user, "QUALITATIVE_PROOFS_DOWNLOAD", tenant, f"정성 증빙 묶음 내려받기: 파일 {made['files']}개", made))
    await session.commit()
    return _zip(name, content)


@router.get("/{track}/best-practice/cover")
async def get_best_practice_cover(track: str, name_open: bool, session: AsyncSession = Depends(get_db),
                                  tenant_id=Depends(get_current_tenant_id)) -> Response:
    try:
        name, content = await submission.best_practice_cover(session, await session.get(Tenant, tenant_id), track, name_open)
    except ReportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(content, media_type=HWPX, headers=_named(name))


@router.get("/{track}/best-practice/values")
async def get_best_practice_values(track: str, session: AsyncSession = Depends(get_db),
                                   tenant_id=Depends(get_current_tenant_id)) -> Response:
    try:
        name, content = await submission.best_practice_values(session, await session.get(Tenant, tenant_id), track)
    except ReportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(content, media_type=XLSX, headers=_named(name))
