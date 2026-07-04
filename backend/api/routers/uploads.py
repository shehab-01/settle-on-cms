"""Upload endpoints.

POST /uploads/{template}/validate — preview: counts, per-row errors, insert/update.
POST /uploads/{template}/commit   — upsert by 학번, batch + audit, recalc if applicable.
GET  /uploads/history             — UploadHistory[] for the 업로드 이력 list.

template in {student-info, illegal-stay, dropout}.
"""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.schemas import UploadHistory
from api.services.upload import analyze, commit_records
from api.services.upload_schemas import resolve_spec
from database import get_db
from models.operations import UploadBatch

router = APIRouter(prefix="/uploads", tags=["uploads"])

_TYPE_LABEL = {
    "STUDENT_INFO": "학생 기본정보",
    "ILLEGAL_STAY": "불법체류 확인",
    "DROPOUT": "중도탈락 현황",
    "LAW_EDU": "한국법령교육 이수",
    "TUITION": "등록금·장학금",
    "TOPIK": "TOPIK 성적",
}

DEFAULT_UPLOADER = "국제처 담당자"


def _require_spec(template: str):
    spec = resolve_spec(template)
    if spec is None:
        raise HTTPException(status_code=404, detail=f"unknown template '{template}'")
    return spec


@router.post("/{template}/validate")
async def validate_upload(
    template: str,
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    spec = _require_spec(template)
    data = await file.read()
    try:
        result = await analyze(spec, data, session, tenant_id)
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
    }


@router.post("/{template}/commit")
async def commit_upload(
    template: str,
    file: UploadFile = File(...),
    uploader: str = Form(DEFAULT_UPLOADER),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    spec = _require_spec(template)
    data = await file.read()
    try:
        result = await analyze(spec, data, session, tenant_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return await commit_records(spec, result, session, tenant_id, uploader)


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
