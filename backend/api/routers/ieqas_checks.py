"""IEQAS v2.3 서식 검증 (WO-10, X-05) and 서식 자동값 대조 (WO-16).

POST /ieqas/form-check — the school's own filled 02 workbook (multipart ``file``) against SettleOn, cell by cell.
    ``save_review=true`` also stores the 대학 검토 값 cells of the file (source ``workbook``). The file itself is
    never stored; each check is audited (IEQAS_FORM_CHECK) and nothing is recalculated.
POST /ieqas/template-check — SettleOn fills the blank 02 template of each track with the school's data, LibreOffice
    recalculates it, and every 재단 양식 값 is compared with SettleOn's. ``download=true`` returns the recalculated
    workbooks as a zip instead of the report. Audited (IEQAS_TEMPLATE_CHECK); nothing is stored.
"""

from __future__ import annotations

import tempfile
from pathlib import Path, PurePath
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from api.services import ieqas_form_check as form_check
from api.services import ieqas_template_check as template_check
from api.services import years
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
    if save_review:
        try:
            await years.ensure_open(session, tenant_id, tenant.eval_year)
        except years.YearError as exc:
            raise HTTPException(409, str(exc)) from exc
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


class TemplateCheckBody(BaseModel):
    tracks: list[str] | None = None  # default: all three


@router.post("/template-check")
async def post_template_check(
    body: TemplateCheckBody | None = None,
    download: bool = Query(False),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
):
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "학교를 찾을 수 없습니다")
    tracks = body.tracks if body else None
    with tempfile.TemporaryDirectory(prefix="template_check_") as tmp:
        try:
            report = await template_check.run(session, tenant, Path(tmp), tracks)
        except template_check.TemplateCheckError as exc:
            raise HTTPException(422, str(exc)) from exc
        payload = template_check.zip_workbooks(report) if download else None
    per_track = " · ".join(f"{t['track_label']} 불일치 {t['counts']['diff']}" for t in report["tracks"])
    session.add(AuditLog(
        tenant_id=tenant.id, actor_user_id=getattr(user, "id", None), action="IEQAS_TEMPLATE_CHECK",
        target_type="ieqas_input", target_id="template_check",
        meta={"summary": f"서식 자동값 대조{' (서식 내려받기)' if download else ''}: {per_track}", "before": None,
              "after": {"eval_year": report["eval_year"], "passed": report["passed"],
                        "tracks": {t["track"]: t["counts"] for t in report["tracks"]}}},
    ))
    await session.flush()
    if download:
        name = f"SettleOn_02_{report['eval_year']}{'_초안' if years.on_draft(session) else ''}.zip"
        return Response(payload, media_type="application/zip",
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})
    for t in report["tracks"]:
        t.pop("workbook")  # a server path, gone with the temp folder
    return report
