"""IEQAS v2.3 서식 검증 (WO-10, X-05).

POST /ieqas/form-check — the school's own filled 02 workbook (multipart ``file``) against SettleOn, cell by cell.
    ``save_review=true`` also stores the 대학 검토 값 cells of the file (source ``workbook``). The file itself is
    never stored; each check is audited (IEQAS_FORM_CHECK) and nothing is recalculated.
"""

from __future__ import annotations

from pathlib import PurePath

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from api.services import ieqas_form_check as form_check
from database import get_db
from models import AuditLog, Tenant, User

router = APIRouter(prefix="/ieqas", tags=["ieqas"])


@router.post("/form-check")
async def post_form_check(
    file: UploadFile = File(...),
    save_review: bool = Form(False),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> dict:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "학교를 찾을 수 없습니다")
    name = PurePath(file.filename or "").name
    if not name.lower().endswith(form_check.EXTENSIONS):
        raise HTTPException(422, "02 서식 엑셀(xlsx) 파일을 올려 주세요")
    content = await file.read(form_check.MAX_BYTES + 1)
    try:
        report = await form_check.check_workbook(session, tenant, content, save_review=save_review, user=user)
    except form_check.FormCheckError as exc:
        raise HTTPException(422, str(exc)) from exc
    counts = report["counts"]
    summary = (f"서식 검증: {name} · 일치 {counts['match']} · 불일치 {counts['diff']} · "
               f"SettleOn 값 없음 {counts['missing']} · 확인 불가 {counts['unknown']}")
    if save_review:
        summary += f" · 대학 검토 값 {report['saved_reviews']}개 저장"
    session.add(AuditLog(
        tenant_id=tenant.id, actor_user_id=getattr(user, "id", None), action="IEQAS_FORM_CHECK",
        target_type="ieqas_input", target_id="form_check",
        meta={"summary": summary, "before": None,
              "after": {"file_name": name, "size_bytes": len(content), "track": report["track"],
                        "passed": report["passed"], "counts": counts,
                        "saved_reviews": report.get("saved_reviews")}},
    ))
    await session.flush()
    return {"file_name": name, **report}
