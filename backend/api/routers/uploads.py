"""Upload endpoints.

GET  /uploads/forms               — the official v2.3 forms (1)(2)(4)–(9): columns, wide columns, options.
GET  /uploads/{template}/template — blank official form (xlsx) with a guide sheet.
POST /uploads/{template}/validate — preview: counts, per-row results and errors, insert/update/delete,
                                    집계 대조, plus the column-mapping payload for the UI.
POST /uploads/{template}/mapping  — 열 연결 저장: files with the same headers are connected this way from now on (WO-H8).
POST /uploads/{template}/errors   — the file's error rows as xlsx, with the messages (오류 행 내려받기).
POST /uploads/{template}/commit   — confirm: replaces the form's data (form 1: in place by 학번), batch + audit,
                                    v2.3 recalculation.
GET  /uploads/history             — UploadHistory[] for the 업로드 이력 list.
GET  /uploads/undo                — what undoing the year's last upload would change (WO-U5).
POST /uploads/undo                — "이 업로드 취소": {"batch_id"} of the previewed upload.

``template`` is the wizard slug (student-info, topik, attendance, illegal-stay, tuition, law-education,
dropout, law-session for the official forms; visa keeps the old merge upload of api/services/upload.py).
Official forms also take ``options`` (JSON, {"amount_basis": "billed"|"paid"} for tuition — U-18;
"amount_confirmed" — WO-V8; "term_from"/"term_to" for a From·To file without a semester column — WO-M2),
``aggregate`` (JSON, the school's own 집계셀 values) and ``aggregate_reason``.

Both validate and commit accept an optional `mapping` form field: a JSON object
{field: column index | null} that overrides matching by name (null = not connected).
Without it, a saved per-tenant mapping profile matching the file's header
fingerprint is auto-applied. commit additionally accepts `save_mapping` (+
`mapping_name`) to persist the effective mapping for reuse. See
docs/upload-mapping.md.
"""

import json
import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from api.schemas import UploadHistory
from api.services import ieqas_undo
from api.services import ieqas_upload as official
from api.services.ieqas_inputs import import_label
from api.services.ieqas_inputs import imports_with_status as disclosure_imports
from api.services.upload import analyze, commit_records, save_mapping_profile
from api.services.upload_schemas import resolve_spec
from api.services.years import is_chosen, is_closed, on_draft
from api.timefmt import kst_text
from database import get_db
from models.foundation import Tenant, User
from models.ieqas import UploadUndo
from models.operations import UploadBatch

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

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

HISTORY_ROWS = 50
MAX_COLUMNS = 16384  # Excel's
DEFAULT_UPLOADER = "국제처 담당자"


def _not_by_year(session: AsyncSession) -> None:
    """비자 is not kept by year: an old file would overwrite the 체류만료일 the school works with now."""
    if is_chosen(session):
        raise HTTPException(status_code=409, detail="비자 자료는 연도별로 나누지 않습니다. 화면의 평가연도를 현재 연도로 "
                                                    "되돌린 뒤 올리세요")


def _require_spec(template: str):
    spec = resolve_spec(template)
    if spec is None:
        raise HTTPException(status_code=404, detail=f"unknown template '{template}'")
    return spec


def _json_object(raw: str | None, name: str) -> dict | None:
    if raw is None or not raw.strip():
        return None
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"{name} is not valid JSON: {exc}")
    if not isinstance(obj, dict):
        raise HTTPException(status_code=400, detail=f"{name} must be a JSON object")
    return obj


def _parse_aggregate(raw: str | None) -> dict[str, int] | None:
    obj = _json_object(raw, "aggregate")
    if obj is None:
        return None
    out = {}
    for k, v in obj.items():
        if v is None or v == "":
            continue
        try:
            out[str(k)] = int(str(v).replace(",", ""))
        except ValueError:
            raise HTTPException(status_code=400, detail=f"집계 값은 정수입니다: {k}") from None
    return out


async def _tenant(session: AsyncSession, tenant_id) -> Tenant:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="학교를 찾을 수 없습니다")
    return tenant


async def _official_analysis(form, file: UploadFile, mapping, options, aggregate, aggregate_reason,
                             session: AsyncSession, tenant_id) -> "official.Analysis":
    tenant = await _tenant(session, tenant_id)
    data = await file.read()
    try:
        return await official.analyze(
            session, tenant, form, data, file.filename or "upload.xlsx", mapping=_parse_mapping(mapping),
            options=_json_object(options, "options"), aggregate=_parse_aggregate(aggregate),
            aggregate_reason=aggregate_reason,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _xlsx(content: bytes, file_name: str) -> Response:
    return Response(content, media_type=XLSX, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(file_name)}"})


@router.get("/forms")
async def official_forms(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)):
    return official.describe_forms((await _tenant(session, tenant_id)).eval_year)


@router.get("/{template}/template")
async def official_template(template: str, session: AsyncSession = Depends(get_db),
                            tenant_id=Depends(get_current_tenant_id)):
    form = official.official_form(template)
    if form is None:
        raise HTTPException(status_code=404, detail=f"no official form for '{template}'")
    year = (await _tenant(session, tenant_id)).eval_year
    draft = on_draft(session)
    return _xlsx(official.template_bytes(form, year, draft),
                 f"양식{form.code}_{form.spec.title}_{year}{'_초안' if draft else ''}.xlsx")


@router.post("/{template}/errors")
async def official_error_rows(
    template: str,
    file: UploadFile = File(...),
    mapping: str | None = Form(None),
    options: str | None = Form(None),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    form = official.official_form(template)
    if form is None:
        raise HTTPException(status_code=404, detail=f"no official form for '{template}'")
    analysis = await _official_analysis(form, file, mapping, options, None, None, session, tenant_id)
    return _xlsx(official.errors_workbook(analysis), f"오류행_양식{form.code}_{form.spec.title}"
                                                       f"{'_초안' if on_draft(session) else ''}.xlsx")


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


class MappingBody(BaseModel):
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")  # of the file's headers, as 검증 returned it
    mapping: dict[str, int | None]


@router.post("/{template}/mapping")
async def save_mapping_of(template: str, body: MappingBody, session: AsyncSession = Depends(get_db),
                          tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    form = official.official_form(template)
    spec = None if form is not None else _require_spec(template)
    known = {c.key for c in form.spec.columns} if form is not None else {c.field for c in spec.columns}
    if set(body.mapping) - known or any(i is not None and not 0 <= i < MAX_COLUMNS for i in body.mapping.values()):
        raise HTTPException(status_code=422, detail="열 연결이 이 양식과 맞지 않습니다")
    if form is not None:
        await official.save_profile(session, await _tenant(session, tenant_id), form, body.fingerprint, body.mapping)
    else:
        await save_mapping_profile(session, tenant_id=tenant_id, spec=spec, fingerprint=body.fingerprint,
                                   mapping=body.mapping)
    await session.commit()
    return {"saved": True}


@router.post("/{template}/validate")
async def validate_upload(
    template: str,
    file: UploadFile = File(...),
    mapping: str | None = Form(None),
    options: str | None = Form(None),
    aggregate: str | None = Form(None),
    aggregate_reason: str | None = Form(None),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    form = official.official_form(template)
    if form is not None:
        analysis = await _official_analysis(form, file, mapping, options, aggregate, aggregate_reason, session,
                                            tenant_id)
        return official.analysis_body(analysis)
    spec = _require_spec(template)
    _not_by_year(session)
    data = await file.read()
    try:
        result = await analyze(
            spec, data, session, tenant_id, mapping=_parse_mapping(mapping)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    notes = await official.visa_notes(session, await _tenant(session, tenant_id), data, file.filename or "upload.xlsx",
                                      mapping is not None or result.profile_applied) if spec.code == "VISA" else {}
    return {
        **notes,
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
    options: str | None = Form(None),
    aggregate: str | None = Form(None),
    aggregate_reason: str | None = Form(None),
    acknowledged: bool = Form(False),  # WO-U1/U2: the 검증 warnings were seen and checked
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
):
    form = official.official_form(template)
    if form is not None:
        analysis = await _official_analysis(form, file, mapping, options, aggregate, aggregate_reason, session,
                                            tenant_id)
        try:
            out = await official.commit(
                session, await _tenant(session, tenant_id), analysis, uploader=uploader,
                actor_user_id=user.id, save_mapping=save_mapping, mapping_name=mapping_name,
                acknowledged=acknowledged,
            )
            await session.commit()  # get_db commits after the response is sent: the screen reloads the history at once
            return out
        except official.ConfirmBlocked as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        except official.NeedsAcknowledgement as exc:
            raise HTTPException(status_code=409, detail=str(exc))
    spec = _require_spec(template)
    _not_by_year(session)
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
    out = await commit_records(
        spec, result, session, tenant_id, uploader, actor_user_id=user.id
    )
    await session.commit()
    return out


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
            .limit(HISTORY_ROWS)
        )
    ).scalars().all()
    tenant = await _tenant(session, tenant_id)
    seen: set[str] = set()
    last = None if await is_closed(session, tenant.id, tenant.eval_year) else await session.scalar(
        select(UploadUndo.batch_id).where(UploadUndo.tenant_id == tenant.id))
    out = []
    for r, used in await disclosure_imports(session, tenant):  # form (10): 대학알리미 공시값 (WO-R9)
        out.append((r.created_at, UploadHistory(
            datetime=kst_text(r.created_at), type=import_label(r), uploader=r.uploader or "-", file=r.file_name,
            total=f"{len(r.matched_rows)}행", success=f"{len(r.matched_rows)}행", error="0행",
            status="현재 적용 중" if used else "대체됨")))
    for b in rows:  # newest first: the first upload met for a form is the one applied now
        out.append((b.uploaded_at, UploadHistory(
            datetime=kst_text(b.uploaded_at),
            type=_type_label(b),
            uploader=b.uploader or "",
            file=(b.meta or {}).get("file_name") or "",
            total=f"{b.total_count}{_unit(b)}",
            success=f"{b.success_count}{_unit(b)}",
            error=f"{b.error_count}{_unit(b)}",
            status=_status(b, seen),
            can_undo=b.id == last,
        )))
    out.sort(key=lambda x: x[0], reverse=True)
    return [row for _, row in out[:HISTORY_ROWS]]


@router.get("/undo")
async def undo_preview(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)):
    """What undoing the last upload would change (the confirm window, WO-U5)."""
    try:
        return await ieqas_undo.preview(session, await _tenant(session, tenant_id))
    except ieqas_undo.UndoError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


class UndoBody(BaseModel):
    batch_id: uuid.UUID


@router.post("/undo")
async def undo_last_upload(
    body: UndoBody,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
):
    try:
        out = await ieqas_undo.undo(session, await _tenant(session, tenant_id), body.batch_id, user)
    except ieqas_undo.UndoError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    await session.commit()  # as the confirm: the screen reloads the history at once
    return out


def _status(b: UploadBatch, seen: set[str]) -> str:
    """WO-U4: an official form's latest upload is 현재 적용 중 and the earlier ones 대체됨 (확정 replaces the
    form's data). The visa file merges by 학번 instead; uploads from before v2.3 merged too."""
    if (b.meta or {}).get("undone"):
        return "취소됨"
    form = (b.meta or {}).get("form")
    if form in official.SPECS:
        status = "대체됨" if form in seen else "현재 적용 중"
        seen.add(form)
        return status
    return "병합 반영" if b.template_code == "VISA" else "이전 방식 (병합)"


def _unit(b: UploadBatch) -> str:
    """Official forms count rows (a student can have several); the old uploads counted students."""
    return "행" if (b.meta or {}).get("form") else "명"


def _type_label(b: UploadBatch) -> str:
    form = (b.meta or {}).get("form")
    if form in official.SPECS:
        return official.SPECS[form].title
    return _TYPE_LABEL.get(b.template_code, b.template_code)
