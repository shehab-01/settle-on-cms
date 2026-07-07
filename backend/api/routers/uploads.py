"""Upload endpoints.

POST /uploads/{template}/validate — preview: counts, per-row errors, insert/update,
                                    plus the column-mapping payload for the UI.
POST /uploads/{template}/commit   — upsert by 학번, batch + audit, recalc if applicable.
GET  /uploads/history             — UploadHistory[] for the 업로드 이력 list.

Both validate and commit accept an optional `mapping` form field: a JSON object
{field: column index | null} that overrides header-alias matching (null = unmap).
Without it, a saved per-tenant mapping profile matching the file's header
fingerprint is auto-applied. commit additionally accepts `save_mapping` (+
`mapping_name`) to persist the effective mapping for reuse. See
docs/upload-mapping.md.
"""

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from api.schemas import UploadHistory
from api.services.upload import analyze, commit_records, save_mapping_profile
from api.services.upload_schemas import resolve_spec
from database import get_db
from models.foundation import User
from models.operations import UploadBatch

router = APIRouter(prefix="/uploads", tags=["uploads"])

_TYPE_LABEL = {
    "STUDENT_INFO": "학생 기본정보",
    "ILLEGAL_STAY": "불법체류 확인",
    "DROPOUT": "중도탈락 현황",
    "LAW_EDU": "한국법령교육 이수",
    "LAW_SESSION": "한국법령교육 운영현황",
    "TUITION": "등록금·장학금",
    "TOPIK": "공인언어능력",
    "VISA": "체류만료일·비자",
    "ATTENDANCE": "출석률",
}

DEFAULT_UPLOADER = "국제처 담당자"


def _require_spec(template: str):
    spec = resolve_spec(template)
    if spec is None:
        raise HTTPException(status_code=404, detail=f"unknown template '{template}'")
    return spec


def _parse_mapping(raw: str | None) -> dict[str, int | None] | None:
    """mapping form field: JSON {field: column index | null}."""
    if raw is None or not raw.strip():
        return None
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"mapping is not valid JSON: {exc}")
    if not isinstance(obj, dict):
        raise HTTPException(status_code=400, detail="mapping must be a JSON object")
    out: dict[str, int | None] = {}
    for k, v in obj.items():
        if v is None:
            out[str(k)] = None
        elif isinstance(v, int) and not isinstance(v, bool):
            out[str(k)] = v
        else:
            raise HTTPException(
                status_code=400,
                detail=f"mapping value for '{k}' must be a column index or null",
            )
    return out


@router.post("/{template}/validate")
async def validate_upload(
    template: str,
    file: UploadFile = File(...),
    mapping: str | None = Form(None),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    spec = _require_spec(template)
    data = await file.read()
    try:
        result = await analyze(
            spec, data, session, tenant_id, mapping=_parse_mapping(mapping)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "template": spec.code,
        "total": result.total,
        "valid": result.valid,
        "error": result.error,
        "preview": {"insert": result.insert, "update": result.update},
        "errors": [
            {"row": e.row, "field": e.field, "message": e.message} for e in result.errors
        ],
        "mapping": result.mapping_info,
    }


@router.post("/{template}/commit")
async def commit_upload(
    template: str,
    file: UploadFile = File(...),
    uploader: str = Form(DEFAULT_UPLOADER),
    mapping: str | None = Form(None),
    save_mapping: bool = Form(False),
    mapping_name: str | None = Form(None),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
):
    spec = _require_spec(template)
    data = await file.read()
    try:
        result = await analyze(
            spec, data, session, tenant_id, mapping=_parse_mapping(mapping)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if save_mapping and result.fingerprint and result.effective_mapping:
        # persist the full effective mapping (auto-matches + overrides) so the
        # profile stands on its own even if aliases evolve later
        await save_mapping_profile(
            session,
            tenant_id=tenant_id,
            spec=spec,
            fingerprint=result.fingerprint,
            mapping=result.effective_mapping,
            name=mapping_name,
        )
    return await commit_records(
        spec, result, session, tenant_id, uploader, actor_user_id=user.id
    )


@router.get("/history", response_model=list[UploadHistory])
async def upload_history(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    rows = (
        await session.execute(
            select(UploadBatch)
            .where(UploadBatch.tenant_id == tenant_id)
            .order_by(UploadBatch.uploaded_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return [
        UploadHistory(
            datetime=b.uploaded_at.strftime("%Y.%m.%d %H:%M"),
            type=_TYPE_LABEL.get(b.template_code, b.template_code),
            uploader=b.uploader or "",
            total=f"{b.total_count}명",
            success=f"{b.success_count}명",
            error=f"{b.error_count}명",
        )
        for b in rows
    ]
