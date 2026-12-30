"""정성 실적 자료 (WO-33), for the 평가연도 being worked on; the same for every track.

GET    /ieqas/qualitative                      — the six 지표 with their state, and the 별첨2 as its zip will be
GET    /ieqas/qualitative/{code}               — one: the form's guide, the text, the files
PUT    /ieqas/qualitative/{code}               — the text on the screen: {"version", "doc", "not_applicable", "na_reason"},
                                                  of the 신규인증 also 별첨1 표 입력: {"form", "rule": {"exists", "text"}}
PUT    /ieqas/qualitative/{code}/done          — 완료로 표시: {"version", "done"}
POST   /ieqas/qualitative/{code}/copy-last-year — the text of the year before: {"version"}
POST   /ieqas/qualitative/{code}/files         — attach a file
PATCH  /ieqas/qualitative/files/{id}           — {"is_proof", "report_page", "ai_allowed", "no_personal_data"}
GET    /ieqas/qualitative/files/{id}           — download it
DELETE /ieqas/qualitative/files/{id}
POST   /ieqas/qualitative/images               — a picture for a text
GET    /ieqas/qualitative/images/{id}

409: the year is closed, or somebody else saved the text first. Attaching, downloading and deleting files, 완료 and the
copy are logged; the saves while typing are not (the row keeps who and when).
"""

from __future__ import annotations

import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from api.services import qualitative as service
from api.services.ieqas_claims import EVIDENCE_MAX_BYTES, evidence_audit
from database import get_db
from ieqas.qualitative.tables import Rule
from models import AuditLog, Tenant, User


router = APIRouter(prefix="/ieqas/qualitative", tags=["qualitative"])


class RuleIn(BaseModel):
    exists: bool | None
    text: str = Field(default="", max_length=2000)  # as on 종합 판정 (api/routers/tenant.py)


class TextIn(BaseModel):
    version: int
    doc: dict
    not_applicable: bool = False
    na_reason: str = ""
    form: dict | None = None
    rule: RuleIn | None = None  # only when it was changed


class DoneIn(BaseModel):
    version: int
    done: bool


class VersionIn(BaseModel):
    version: int


class FileIn(BaseModel):
    is_proof: bool | None = None
    report_page: int | None = None
    ai_allowed: bool | None = None
    no_personal_data: bool = False


def _refusal(exc: Exception) -> HTTPException:
    status = 404 if isinstance(exc, service.NotFound) else 409 if isinstance(exc, service.Conflict) else 422
    return HTTPException(status_code=status, detail=str(exc))


REFUSED = (service.NotFound, service.QualitativeError)


def _audit(session: AsyncSession, tenant: Tenant, user: User, action: str, target: str, summary: str,
           before: dict | None = None, after: dict | None = None) -> None:
    session.add(AuditLog(tenant_id=tenant.id, actor_user_id=user.id, action=action, target_type="qualitative",
                         target_id=target, meta={"summary": f"정성 실적 자료 {summary}", "eval_year": tenant.eval_year,
                                                 "before": before, "after": after}))


def _name(tenant: Tenant, code: str) -> str:
    return next(f"{i['no']} {i['name']}" for i in service.listed(tenant) if i["code"] == code)


@router.get("")
async def get_overview(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)) -> dict:
    return await service.overview(session, await session.get(Tenant, tenant_id))


@router.post("/images", status_code=201)
async def post_image(file: UploadFile = File(...), session: AsyncSession = Depends(get_db),
                     tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    content = await file.read(service.IMAGE_BYTES + 1)
    try:
        image = await service.add_image(session, await session.get(Tenant, tenant_id), content, user)
    except REFUSED as exc:
        raise _refusal(exc) from exc
    await session.commit()  # get_db commits after the response is sent: the page asks for the picture at once
    return {"id": str(image.id), "width": image.width, "height": image.height}


@router.get("/images/{image_id}")
async def get_image(image_id: uuid.UUID, session: AsyncSession = Depends(get_db),
                    tenant_id=Depends(get_current_tenant_id)) -> Response:
    try:
        image = await service.image(session, tenant_id, image_id)
    except REFUSED as exc:
        raise _refusal(exc) from exc
    return Response(image.content, media_type=image.content_type, headers={
        "Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"})


@router.patch("/files/{file_id}")
async def patch_file(file_id: uuid.UUID, body: FileIn, session: AsyncSession = Depends(get_db),
                     tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await session.get(Tenant, tenant_id)
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None or k == "report_page"}
    try:
        f = await service.change_file(session, tenant, file_id, changes, user)
    except REFUSED as exc:
        raise _refusal(exc) from exc
    if "ai_allowed" in changes:
        _audit(session, tenant, user, "QUALITATIVE_FILE_AI", str(f.id),
               f"AI 참고 {'허용' if f.ai_allowed else '해제'}: {f.file_name}", after={"ai_allowed": f.ai_allowed})
    await session.commit()
    return service.file_out(f)


@router.get("/files/{file_id}")
async def download_file(file_id: uuid.UUID, session: AsyncSession = Depends(get_db),
                        tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> Response:
    tenant = await session.get(Tenant, tenant_id)
    try:
        f = await service.get_file(session, tenant, file_id, with_content=True)
    except REFUSED as exc:
        raise _refusal(exc) from exc
    _audit(session, tenant, user, "QUALITATIVE_FILE_DOWNLOAD", str(f.id), f"파일 내려받기: {f.file_name}",
           after=evidence_audit(f))
    return Response(f.content, media_type=f.content_type, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f.file_name)}", "X-Content-Type-Options": "nosniff"})


@router.delete("/files/{file_id}")
async def delete_file(file_id: uuid.UUID, session: AsyncSession = Depends(get_db),
                      tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await session.get(Tenant, tenant_id)
    try:
        f = await service.get_file(session, tenant, file_id)
    except REFUSED as exc:
        raise _refusal(exc) from exc
    _audit(session, tenant, user, "QUALITATIVE_FILE_DELETE", str(f.id), f"파일 삭제: {_name(tenant, f.code)} · {f.file_name}",
           before=evidence_audit(f))
    await session.delete(f)
    await session.commit()
    return {"ok": True}


@router.get("/{code}")
async def get_one(code: str, session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)) -> dict:
    try:
        return await service.detail(session, await session.get(Tenant, tenant_id), code)
    except REFUSED as exc:
        raise _refusal(exc) from exc


@router.put("/{code}")
async def put_text(code: str, body: TextIn, session: AsyncSession = Depends(get_db),
                   tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await session.get(Tenant, tenant_id)
    before = service.rule_of(tenant)
    rule = body.rule and Rule(body.rule.exists, body.rule.text.replace("\r\n", "\n").strip() if body.rule.exists else "")
    try:
        saved = await service.save(session, tenant, code, body.version, body.doc, body.not_applicable, body.na_reason, user,
                                   body.form, rule)
    except REFUSED as exc:
        raise _refusal(exc) from exc
    if (after := service.rule_of(tenant)) != before:  # a setting of the school, logged as on 종합 판정
        _audit(session, tenant, user, "TENANT_CONFIG_UPDATE", code, "30% 규정 변경",
               {"video30_rule_exists": before.exists, "video30_rule_text": before.text},
               {"video30_rule_exists": after.exists, "video30_rule_text": after.text})
    await session.commit()
    return saved


@router.put("/{code}/done")
async def put_done(code: str, body: DoneIn, session: AsyncSession = Depends(get_db),
                   tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await session.get(Tenant, tenant_id)
    try:
        saved = await service.mark_done(session, tenant, code, body.version, body.done, user)
    except REFUSED as exc:
        raise _refusal(exc) from exc
    _audit(session, tenant, user, "QUALITATIVE_DONE", code,
           f"{'완료' if body.done else '완료 취소'}: {_name(tenant, code)}", after={"state": saved["state"]})
    await session.commit()
    return saved


@router.post("/{code}/copy-last-year")
async def post_copy(code: str, body: VersionIn, session: AsyncSession = Depends(get_db),
                    tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await session.get(Tenant, tenant_id)
    try:
        saved = await service.copy_last_year(session, tenant, code, body.version, user)
    except REFUSED as exc:
        raise _refusal(exc) from exc
    _audit(session, tenant, user, "QUALITATIVE_COPY", code, f"지난 연도 내용 불러오기: {_name(tenant, code)}",
           after={"from": tenant.eval_year - 1})
    await session.commit()
    return saved


@router.post("/{code}/files", status_code=201)
async def post_file(code: str, file: UploadFile = File(...), session: AsyncSession = Depends(get_db),
                    tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await session.get(Tenant, tenant_id)
    content = await file.read(EVIDENCE_MAX_BYTES + 1)
    try:
        f = await service.add_file(session, tenant, code, file.filename or "", content, file.content_type, user)
    except REFUSED as exc:
        raise _refusal(exc) from exc
    _audit(session, tenant, user, "QUALITATIVE_FILE_CREATE", str(f.id),
           f"파일 첨부: {_name(tenant, code)} · {f.file_name}", after=evidence_audit(f))
    await session.commit()
    return service.file_out(f)
