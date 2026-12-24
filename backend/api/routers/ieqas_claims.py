"""IEQAS v2.3 소명 입력 and 증빙 (WO-08, wireframe screen 08), 공시 불일치 증빙 (WO-09, screen 09).

GET    /ieqas/claims                              — 소명 counts per indicator (the screen's tabs)
GET    /ieqas/claims/{indicator}                  — who a 소명 can apply to, the 소명 set, 소명 전 / 소명 후
PUT    /ieqas/claims/{indicator}[?dry_run=true]   — replace the set ({claims} for 언어·중도탈락, {rows} for
                                                    등록금·법령교육); dry_run returns the values without saving
POST   /ieqas/evidence                            — attach a 소명 증빙 file to (indicator, 학번)
GET    /ieqas/evidence/{id}                       — download it
DELETE /ieqas/evidence/{id}                       — remove it
POST   /ieqas/disclosures/{indicator}/evidence    — attach a file to the 공시 불일치 소명 (indicator, base_year)
GET    /ieqas/disclosures/evidence/{id}           — download it
DELETE /ieqas/disclosures/evidence/{id}           — remove it

Every change is audited; 소명 and 소명 증빙 changes recalculate (the response carries ``ieqas``).
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import date
from decimal import Decimal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from api.deps import get_current_tenant_id, require_active
from api.services import ieqas_claims as claims
from api.services import ieqas_inputs as inputs
from api.services.ieqas_recalc import recalculate_quietly
from database import get_db
from ieqas.calc.verdict import LABELS
from models import AuditLog, DisclosureEvidenceFile, Tenant, User

router = APIRouter(prefix="/ieqas", tags=["ieqas"])


class ClaimIn(BaseModel):
    student_no: str = Field(min_length=1, max_length=40)
    code: int
    other_reason: str | None = Field(default=None, max_length=2000)
    term: str | None = Field(default=None, max_length=20)
    pretest_score: Decimal | None = None  # 언어 ③ 사전평가 점수 (WO-R4)
    completed_on: date | None = None  # 언어 신입 ⑤ 어학연수 수료일


class RowClaimIn(BaseModel):
    student_no: str = Field(min_length=1, max_length=40)
    key: str = Field(min_length=1, max_length=40)  # 학기 (등록금), 프로그램ID or "@none" = no form (7) row (법령교육)
    reason: int | None = None  # 소명 사유
    memo: str | None = Field(default=None, max_length=2000)


class ClaimsPut(BaseModel):
    claims: list[ClaimIn] | None = None
    rows: list[RowClaimIn] | None = None


async def _tenant(session: AsyncSession, tenant_id) -> Tenant:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "tenant not found")
    return tenant


def _audit(session, tenant, user, action: str, target: str, summary: str, before, after) -> None:
    session.add(AuditLog(tenant_id=tenant.id, actor_user_id=getattr(user, "id", None), action=action,
                         target_type="ieqas_claim", target_id=target,
                         meta={"summary": summary, "before": before, "after": after}))


def _uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise HTTPException(404, "증빙 파일을 찾을 수 없습니다") from exc


def _download(f) -> Response:
    return Response(f.content, media_type=f.content_type,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(f.file_name)}"})


# ───────────── 소명 ─────────────


@router.get("/claims")
async def claims_overview(session: AsyncSession = Depends(get_db),
                          tenant_id=Depends(get_current_tenant_id)) -> list[dict]:
    return await claims.overview(session, await _tenant(session, tenant_id))


@router.get("/claims/{indicator}")
async def claims_view(indicator: str, session: AsyncSession = Depends(get_db),
                      tenant_id=Depends(get_current_tenant_id)) -> dict:
    tenant = await _tenant(session, tenant_id)
    try:
        return await claims.view(session, tenant, indicator)
    except claims.ClaimError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.put("/claims/{indicator}")
async def claims_put(indicator: str, body: ClaimsPut, dry_run: bool = False, session: AsyncSession = Depends(get_db),
                     tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await _tenant(session, tenant_id)
    try:
        claims.check_indicator(indicator)
    except claims.ClaimError as exc:
        raise HTTPException(404, str(exc)) from exc
    row_kind = indicator in claims.ROW_CLAIMS
    if (body.rows if row_kind else body.claims) is None:
        raise HTTPException(422, "rows가 필요합니다 (등록금·법령교육)" if row_kind else "claims가 필요합니다")
    edits = [claims.ClaimEdit(c.student_no, c.code, c.other_reason, c.term, c.pretest_score,
                              c.completed_on) for c in body.claims or []]
    rows = [claims.RowClaim(r.student_no, r.key, r.reason, r.memo) for r in body.rows or []]
    label = LABELS.get(indicator, indicator)
    try:
        if dry_run:
            return await claims.view(session, tenant, indicator, proposed=None if row_kind else edits,
                                     proposed_rows=rows if row_kind else None)
        if row_kind:
            old, new = await claims.save_rows(session, tenant, indicator, rows)
            if old or new:
                _audit(session, tenant, user, "IEQAS_CLAIMS_UPDATE", indicator,
                       f"소명 표시 변경: {label} (이전 {len(old)}건, 이후 {len(new)}건)", {"claimed": old}, {"claimed": new})
        else:
            before, after = await claims.save(session, tenant, indicator, edits)
            changed = sorted(no for no in before.keys() | after.keys() if before.get(no) != after.get(no))
            if changed:
                _audit(session, tenant, user, "IEQAS_CLAIMS_UPDATE", indicator,
                       f"소명 입력: {label} ({len(changed)}명 변경)",
                       {no: before.get(no) for no in changed}, {no: after.get(no) for no in changed})
    except claims.ClaimError as exc:
        raise HTTPException(422, str(exc)) from exc
    ieqas = await recalculate_quietly(session, tenant.id)
    return {**await claims.view(session, tenant, indicator), "ieqas": ieqas}


# ───────────── 소명 증빙 ─────────────


@router.post("/evidence", status_code=201)
async def evidence_upload(indicator: str = Form(...), student_no: str = Form(...), file: UploadFile = File(...),
                          session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id),
                          user: User = Depends(require_active)) -> dict:
    tenant = await _tenant(session, tenant_id)
    content = await file.read()
    try:
        f = await claims.add_evidence(session, tenant, indicator, student_no, file.filename or "", content,
                                      file.content_type, getattr(user, "id", None))
    except claims.ClaimError as exc:
        raise HTTPException(422, str(exc)) from exc
    _audit(session, tenant, user, "IEQAS_EVIDENCE_CREATE", f"{indicator}:{f.student_no}",
           f"소명 증빙 첨부: {LABELS.get(indicator, indicator)} {f.student_no} · {f.file_name}",
           None, claims.evidence_audit(f))
    ieqas = await recalculate_quietly(session, tenant.id)
    return {**claims.evidence_out(f), "ieqas": ieqas}


@router.get("/evidence/{evidence_id}")
async def evidence_download(evidence_id: str, session: AsyncSession = Depends(get_db),
                            tenant_id=Depends(get_current_tenant_id)) -> Response:
    tenant = await _tenant(session, tenant_id)
    try:
        f = await claims.get_evidence(session, tenant, _uuid(evidence_id), with_content=True)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    return _download(f)


@router.delete("/evidence/{evidence_id}")
async def evidence_delete(evidence_id: str, session: AsyncSession = Depends(get_db),
                          tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await _tenant(session, tenant_id)
    try:
        f = await claims.get_evidence(session, tenant, _uuid(evidence_id))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    _audit(session, tenant, user, "IEQAS_EVIDENCE_DELETE", f"{f.indicator}:{f.student_no}",
           f"소명 증빙 삭제: {LABELS.get(f.indicator, f.indicator)} {f.student_no} · {f.file_name}",
           claims.evidence_audit(f), None)
    await session.delete(f)
    await session.flush()
    return {"ok": True, "ieqas": await recalculate_quietly(session, tenant.id)}


# ───────────── 공시 불일치 증빙 ─────────────


async def _disclosure_evidence(session, tenant, evidence_id: str, *, with_content: bool = False):
    stmt = select(DisclosureEvidenceFile).where(DisclosureEvidenceFile.id == _uuid(evidence_id),
                                                DisclosureEvidenceFile.tenant_id == tenant.id)
    if with_content:
        stmt = stmt.options(undefer(DisclosureEvidenceFile.content))
    f = await session.scalar(stmt)
    if f is None:
        raise HTTPException(404, "증빙 파일을 찾을 수 없습니다")
    return f


@router.post("/disclosures/{indicator}/evidence", status_code=201)
async def disclosure_evidence_upload(indicator: str, base_year: int = Form(...), file: UploadFile = File(...),
                                     session: AsyncSession = Depends(get_db),
                                     tenant_id=Depends(get_current_tenant_id),
                                     user: User = Depends(require_active)) -> dict:
    if indicator not in inputs.DISCLOSURE_INDICATORS:
        raise HTTPException(404, "공시 지표가 아닙니다 (lang_enrolled, dropout)")
    tenant = await _tenant(session, tenant_id)
    content = await file.read()
    try:
        name, ctype = claims.checked_file(file.filename or "", content, file.content_type)
    except claims.ClaimError as exc:
        raise HTTPException(422, str(exc)) from exc
    f = DisclosureEvidenceFile(tenant_id=tenant.id, course_type=tenant.course_type, indicator=indicator,
                               base_year=base_year, file_name=name, content_type=ctype, size_bytes=len(content),
                               sha256=hashlib.sha256(content).hexdigest(), content=content,
                               uploaded_by=getattr(user, "id", None))
    session.add(f)
    await session.flush()
    _audit(session, tenant, user, "IEQAS_DISCLOSURE_EVIDENCE_CREATE", f"{indicator}:{base_year}",
           f"공시 불일치 증빙 첨부: {LABELS.get(indicator, indicator)} ({base_year}) · {name}",
           None, claims.evidence_audit(f))
    return await inputs.compare(session, tenant)


@router.get("/disclosures/evidence/{evidence_id}")
async def disclosure_evidence_download(evidence_id: str, session: AsyncSession = Depends(get_db),
                                       tenant_id=Depends(get_current_tenant_id)) -> Response:
    tenant = await _tenant(session, tenant_id)
    return _download(await _disclosure_evidence(session, tenant, evidence_id, with_content=True))


@router.delete("/disclosures/evidence/{evidence_id}")
async def disclosure_evidence_delete(evidence_id: str, session: AsyncSession = Depends(get_db),
                                     tenant_id=Depends(get_current_tenant_id),
                                     user: User = Depends(require_active)) -> dict:
    tenant = await _tenant(session, tenant_id)
    f = await _disclosure_evidence(session, tenant, evidence_id)
    _audit(session, tenant, user, "IEQAS_DISCLOSURE_EVIDENCE_DELETE", f"{f.indicator}:{f.base_year}",
           f"공시 불일치 증빙 삭제: {LABELS.get(f.indicator, f.indicator)} ({f.base_year}) · {f.file_name}",
           claims.evidence_audit(f), None)
    await session.delete(f)
    await session.flush()
    return await inputs.compare(session, tenant)
