"""IEQAS v2.3 screen inputs (WO-05, WO-09: 내국인 집계, 공시값, 학과 → 계열).

GET  /ieqas/domestic                       — 내국인 학생 수·등록금·장학금 by 산출 학기
PUT  /ieqas/domestic                       — replace them
GET  /ieqas/dept-field-map                 — 학과 → 계열 map, plus the 학과 of form (1) not in it
PUT  /ieqas/dept-field-map                 — replace the map
GET  /ieqas/disclosures                    — 공시값 (latest base year per indicator)
PUT  /ieqas/disclosures/{indicator}        — typed-in 공시값 (lang_enrolled | dropout)
PATCH /ieqas/disclosures/{indicator}/reason — 불일치 사유
POST /ieqas/disclosures/preview            — 파일 검증 of a 대학알리미 file: what 확정 would replace (nothing stored)
POST /ieqas/disclosures/import             — 대학알리미 4-바-1/4-바-2 file → 공시값 (and the comparison)
GET  /ieqas/disclosures/imports            — imported files
GET  /ieqas/disclosures/compare            — 공시 대조: SettleOn 소명 전 vs 공시
GET  /ieqas/school-names                   — this school's names in 공시 files
PUT  /ieqas/school-names                   — replace them (school admin)
GET  /ieqas/missing                        — 미입력 items holding indicators at 확정 불가 (WO-18)
POST /ieqas/supplement                     — 보완 입력: fill items in or change saved ones (all or nothing)
DELETE /ieqas/supplement/{id}              — 저장한 항목 → "선택": the row's own value again (WO-H4)

Every change is audited and recalculates the school's v2.3 result (the response carries ``ieqas``).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active, require_tenant_admin
from api.services import ieqas_inputs as inputs
from api.services import ieqas_supplement as supplement
from api.services.ieqas_recalc import recalculate_quietly
from database import get_db
from ieqas.domain import Indicator
from models import AuditLog, Tenant, User

router = APIRouter(prefix="/ieqas", tags=["ieqas"])


class DomesticRow(BaseModel):
    """내국인 집계: 학기별 내국인 학생 수(④), 등록금 총액(⑤), 장학금 총액(⑥) — 원 단위."""

    semester: str
    student_count: int = Field(ge=0)
    tuition_total: int = Field(ge=0)
    scholarship_total: int = Field(ge=0)


class DeptFieldRow(BaseModel):
    department: str = Field(min_length=1, max_length=120)
    field_group: str = Field(min_length=1, max_length=120)


class LangDisclosure(BaseModel):
    """공시값 4-바-1 학위과정 언어능력 (재학 소명 전)."""

    title_year: int | None = None  # None: the 평가연도's own (``inputs.disclosure_years``)
    base_year: int | None = None
    enrolled_degree: int | None = Field(default=None, ge=0)
    enrolled_grad: int | None = Field(default=None, ge=0)
    topik_degree: int | None = Field(default=None, ge=0)
    topik_grad: int | None = Field(default=None, ge=0)
    english_track_degree: int | None = Field(default=None, ge=0)
    english_track_grad: int | None = Field(default=None, ge=0)
    english_country_degree: int | None = Field(default=None, ge=0)
    english_country_grad: int | None = Field(default=None, ge=0)
    mismatch_reason: str | None = None


class DropoutDisclosure(BaseModel):
    """공시값 4-바-2 학위과정 재적·중도탈락 + C-1 소명 값."""

    title_year: int | None = None
    base_year: int | None = None
    enrolled: int | None = Field(default=None, ge=0)
    dropped: int | None = Field(default=None, ge=0)
    claimed_enrolled: int | None = Field(default=None, ge=0)
    claimed_dropped: int | None = Field(default=None, ge=0)
    mismatch_reason: str | None = None


class Reason(BaseModel):
    reason: str | None = None


class SupplementItem(BaseModel):
    source: str  # form: "1" 학생 기본정보, "6" 등록금, "9" 법령교육 운영
    field: str  # form column key, as GET /ieqas/missing lists it
    value: str | int | float | bool | None = None
    student_no: str | None = None
    semester: str | None = None
    program_id: str | None = None


class SupplementBody(BaseModel):
    items: list[SupplementItem] = Field(min_length=1, max_length=5000)


class SchoolName(BaseModel):
    alias: str = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=300)


DISCLOSURE_MODELS = {str(Indicator.LANG_ENROLLED): LangDisclosure, str(Indicator.DROPOUT): DropoutDisclosure}
LABELS = {str(Indicator.LANG_ENROLLED): "공인언어능력(재학)", str(Indicator.DROPOUT): "중도탈락률"}


async def _tenant(session: AsyncSession, tenant_id) -> Tenant:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "학교를 찾을 수 없습니다")
    return tenant


def _changed(before: dict, after: dict) -> tuple[dict, dict]:
    keys = sorted(set(before) | set(after), key=str)
    keys = [k for k in keys if before.get(k) != after.get(k)]
    return {k: before.get(k) for k in keys}, {k: after.get(k) for k in keys}


def _audit(session: AsyncSession, tenant: Tenant, user, action: str, target: str, summary: str,
           before: dict | None, after: dict | None) -> None:
    session.add(AuditLog(tenant_id=tenant.id, actor_user_id=getattr(user, "id", None), action=action,
                         target_type="ieqas_input", target_id=target,
                         meta={"summary": summary, "before": before, "after": after}))


def _disclosure_indicator(indicator: str) -> str:
    if indicator not in DISCLOSURE_MODELS:
        raise HTTPException(404, "공시 지표가 아닙니다 (lang_enrolled, dropout)")
    return indicator


# ───────────── 내국인 집계 ─────────────


@router.get("/domestic")
async def get_domestic(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)) -> dict:
    return await inputs.get_domestic(session, await _tenant(session, tenant_id))


@router.put("/domestic")
async def put_domestic(body: list[DomesticRow], session: AsyncSession = Depends(get_db),
                       tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await _tenant(session, tenant_id)
    try:
        before, after = await inputs.put_domestic(session, tenant, [r.model_dump() for r in body])
    except inputs.InputError as exc:
        raise HTTPException(422, str(exc)) from exc
    b, a = _changed(before, after)
    if a:
        _audit(session, tenant, user, "IEQAS_DOMESTIC_UPDATE", "domestic", "내국인 집계 변경", b, a)
    return {**await inputs.get_domestic(session, tenant), "ieqas": await recalculate_quietly(session, tenant.id)}


# ───────────── 학과 → 계열 ─────────────


@router.get("/dept-field-map")
async def get_dept_map(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)) -> dict:
    return await inputs.get_dept_map(session, await _tenant(session, tenant_id))


@router.put("/dept-field-map")
async def put_dept_map(body: list[DeptFieldRow], session: AsyncSession = Depends(get_db),
                       tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await _tenant(session, tenant_id)
    try:
        before, after = await inputs.put_dept_map(session, tenant, [r.model_dump() for r in body])
    except inputs.InputError as exc:
        raise HTTPException(422, str(exc)) from exc
    b, a = _changed(before, after)
    if b or a:
        _audit(session, tenant, user, "IEQAS_DEPT_MAP_UPDATE", "dept_map", f"학과 → 계열 매핑 변경: {len(a)}개 학과", b, a)
    return {**await inputs.get_dept_map(session, tenant), "ieqas": await recalculate_quietly(session, tenant.id)}


# ───────────── 공시값 (양식 10) ─────────────


@router.get("/disclosures")
async def get_disclosures(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)) -> dict:
    return await inputs.get_disclosures(session, await _tenant(session, tenant_id))


@router.get("/disclosures/imports")
async def list_imports(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)) -> list:
    return await inputs.list_imports(session, await _tenant(session, tenant_id))


@router.get("/disclosures/compare")
async def get_compare(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)) -> dict:
    return await inputs.compare(session, await _tenant(session, tenant_id))


@router.post("/disclosures/preview")
async def preview_disclosure(
    file: UploadFile = File(...),
    school_level: str | None = Form(None),
    title_year: int | None = Form(None),
    school_name: str | None = Form(None),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> dict:
    tenant = await _tenant(session, tenant_id)
    try:
        return await inputs.preview_disclosure(session, tenant, file.filename or "disclosure.xlsx", await file.read(),
                                               school_level=school_level or None, title_year=title_year,
                                               school_name=school_name or None)
    except ValueError as exc:  # UploadError and unreadable files
        raise HTTPException(422, str(exc)) from exc


@router.post("/disclosures/import", status_code=201)
async def import_disclosure(
    file: UploadFile = File(...),
    school_level: str | None = Form(None),
    title_year: int | None = Form(None),
    school_name: str | None = Form(None),
    acknowledged: bool = Form(False),  # the 검증 warnings were seen and checked
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> dict:
    tenant = await _tenant(session, tenant_id)
    content = await file.read()
    try:
        record = await inputs.import_disclosure(session, tenant, file.filename or "disclosure.xlsx", content,
                                                school_level=school_level or None, title_year=title_year,
                                                school_name=school_name or None, acknowledged=acknowledged,
                                                uploader=getattr(user, "name", None) or "")
    except inputs.NeedsAcknowledgement as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:  # UploadError and unreadable files
        raise HTTPException(422, str(exc)) from exc
    body = inputs.import_body(record)
    _audit(session, tenant, user, "IEQAS_DISCLOSURE_IMPORT", f"import:{record.file_kind}",
           f"공시 파일 가져오기: {record.file_name}", None, {k: v for k, v in body.items() if k not in ("created_at", "datetime")})
    ieqas = await recalculate_quietly(session, tenant.id)
    out = {"import": body, "compare": await inputs.compare(session, tenant), "ieqas": ieqas}
    await session.commit()  # get_db commits after the response is sent: the screen reloads the history at once
    return out


@router.put("/disclosures/{indicator}")
async def put_disclosure(indicator: str, body: dict, session: AsyncSession = Depends(get_db),
                         tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    indicator = _disclosure_indicator(indicator)
    try:
        data = DISCLOSURE_MODELS[indicator].model_validate(body).model_dump()
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from exc
    tenant = await _tenant(session, tenant_id)
    for field, year in (await inputs.disclosure_years(session, tenant, indicator)).items():
        data[field] = data[field] or year
    try:
        before, after = await inputs.put_disclosure(session, tenant, indicator, data)
    except inputs.InputError as exc:
        raise HTTPException(422, str(exc)) from exc
    b, a = _changed(before or {}, after)
    if a:
        _audit(session, tenant, user, "IEQAS_DISCLOSURE_UPDATE", indicator,
               f"공시값 직접 입력: {LABELS[indicator]} ({data['base_year']})", b if before is not None else None, a)
    ieqas = await recalculate_quietly(session, tenant.id)
    return {**await inputs.get_disclosures(session, tenant), "ieqas": ieqas}


@router.patch("/disclosures/{indicator}/reason")
async def set_reason(indicator: str, body: Reason, session: AsyncSession = Depends(get_db),
                     tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    """불일치 사유 (공시와 다르면 사유 입력 후 진행)."""
    indicator = _disclosure_indicator(indicator)
    tenant = await _tenant(session, tenant_id)
    try:
        before, after = await inputs.set_reason(session, tenant, indicator, body.reason)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    if before != after:
        _audit(session, tenant, user, "IEQAS_DISCLOSURE_REASON", indicator, f"공시 불일치 사유: {LABELS[indicator]}",
               {"mismatch_reason": before}, {"mismatch_reason": after})
    return await inputs.compare(session, tenant)


# ───────────── 학교명 매핑 ─────────────


@router.get("/school-names")
async def get_school_names(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)) -> dict:
    return await inputs.get_school_names(session, await _tenant(session, tenant_id))


@router.put("/school-names")
async def put_school_names(body: list[SchoolName], session: AsyncSession = Depends(get_db),
                           user: User = Depends(require_tenant_admin)) -> dict:
    tenant = await _tenant(session, user.tenant_id)
    before = await inputs.get_school_names(session, tenant)
    try:
        await inputs.put_school_names(session, tenant, [r.model_dump() for r in body])
    except inputs.InputError as exc:
        raise HTTPException(422, str(exc)) from exc
    after = await inputs.get_school_names(session, tenant)
    if before["aliases"] != after["aliases"]:
        _audit(session, tenant, user, "IEQAS_SCHOOL_NAMES_UPDATE", "school_names", "공시 학교명 별칭 변경",
               {"aliases": before["aliases"]}, {"aliases": after["aliases"]})
    return after


# ───────────── 보완 입력 (WO-18) ─────────────


@router.get("/missing")
async def get_missing(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)) -> dict:
    return await supplement.missing(session, await _tenant(session, tenant_id))


@router.post("/supplement")
async def post_supplement(body: SupplementBody, session: AsyncSession = Depends(get_db),
                          tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await _tenant(session, tenant_id)
    try:
        updated = await supplement.apply(session, tenant, [i.model_dump() for i in body.items], user)
    except supplement.SupplementError as exc:
        raise HTTPException(422, {"message": str(exc), "problems": exc.problems}) from exc
    ieqas = await recalculate_quietly(session, tenant.id)
    return {"updated": updated, "ieqas": ieqas, **await supplement.missing(session, tenant)}


@router.delete("/supplement/{record_id}")
async def delete_supplement(record_id: uuid.UUID, session: AsyncSession = Depends(get_db),
                            tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    tenant = await _tenant(session, tenant_id)
    try:
        await supplement.revert(session, tenant, record_id, user)
    except supplement.SupplementError as exc:
        raise HTTPException(404, str(exc)) from exc
    ieqas = await recalculate_quietly(session, tenant.id)
    return {"updated": 1, "ieqas": ieqas, **await supplement.missing(session, tenant)}
