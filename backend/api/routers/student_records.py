"""Single-student record editing (P2) — enter/correct one student's indicator
data in the UI instead of Excel. Each domain table is unique per (tenant, student),
so every endpoint UPSERTS the one record and re-runs the affected indicator's recalc.

  PUT/DELETE /students/{sno}/{visa|illegal-stay|dropout|tuition|law-education|topik|attendance}
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from api.services.recalc import (
    recalc_dropout,
    recalc_illegal_stay,
    recalc_language,
    recalc_law_education,
    recalc_tuition,
)
from database import get_db
from models.domain import (
    AttendanceRecord,
    DropoutRecord,
    IllegalStayConfirmation,
    LawEducationCompletion,
    Student,
    TopikScore,
    TuitionRecord,
    VisaRecord,
)
from models.foundation import AuditLog, User

router = APIRouter(prefix="/students", tags=["students"])

from api.config import tenant_eval_year
from api.services.ieqas_recalc import recalculate_quietly

DOMAIN_KR = {
    "visa": "비자", "illegal-stay": "불법체류", "dropout": "중도탈락",
    "tuition": "등록금", "law-education": "법령교육", "topik": "공인언어",
    "attendance": "출석",
}

_RECALC = {
    "illegal-stay": recalc_illegal_stay,
    "dropout": recalc_dropout,
    "tuition": recalc_tuition,
    "law-education": recalc_law_education,
    "topik": recalc_language,
}


# ── request bodies (fields mirror the domain models) ────────────────────────
class VisaIn(BaseModel):
    visa_type: str | None = None
    expiry_date: date
    issue_date: date | None = None
    # 연장·예약 workflow (visa router의 EXT_STATUSES와 동일 값)
    extension_status: str | None = None
    extension_apply_date: date | None = None
    appointment_at: date | None = None
    appointment_reason: str | None = None
    appointment_org: str | None = None


class IllegalIn(BaseModel):
    confirmed: bool = True
    notified: bool | None = None
    confirmed_date: date
    reason: str | None = None
    source: str | None = None


class DropoutIn(BaseModel):
    dropout_date: date
    dropout_type: str | None = None
    reason: str | None = None


class TuitionIn(BaseModel):
    registered: bool = True
    tuition_paid: Decimal = Field(ge=0)
    scholarship: Decimal = Field(default=0, ge=0)
    semester: str | None = None


class LawEduIn(BaseModel):
    completed: bool = True
    session_no: str | None = None
    education_date: date | None = None
    education_hours: int | None = None


class TopikIn(BaseModel):
    applicant_type: str  # NEW | ENROLLED
    competency_type: str = "TOPIK"
    topik_level: int | None = None
    recognized_level: str | None = None
    test_date: date | None = None
    test_type: str | None = None


class AttendanceIn(BaseModel):
    attendance_rate: Decimal = Field(ge=0)
    semester: str | None = None


# ── helpers ─────────────────────────────────────────────────────────────────
async def _ensure_student(session: AsyncSession, tenant_id, sno: str) -> None:
    ok = await session.scalar(
        select(Student.id).where(Student.tenant_id == tenant_id, Student.student_no == sno)
    )
    if ok is None:
        raise HTTPException(status_code=404, detail=f"student {sno} not found")


async def _upsert(session, model, tenant_id, sno: str, values: dict) -> None:
    rec = await session.scalar(
        select(model).where(model.tenant_id == tenant_id, model.student_no == sno)
    )
    if rec is None:
        session.add(model(tenant_id=tenant_id, student_no=sno, **values))
    else:
        for k, v in values.items():
            setattr(rec, k, v)
    await session.flush()


async def _recalc(session, tenant_id, key: str, user: User):
    """Run the affected indicator's recalc; tolerate a missing prerequisite
    (e.g. tuition needs the domestic-tuition baseline)."""
    fn = _RECALC.get(key)
    if fn is None:
        return None
    try:
        eval_year = await tenant_eval_year(session, tenant_id)
        await fn(session, tenant_id=tenant_id, eval_year=eval_year, actor_user_id=user.id)
        return "ok"
    except ValueError as exc:
        return str(exc)
    finally:
        await recalculate_quietly(session, tenant_id)  # v2.3; failures are logged, never raised


def _audit(session, tenant_id, user, action, sno, key):
    session.add(
        AuditLog(
            tenant_id=tenant_id, actor_user_id=user.id, action=action,
            target_type="students", target_id=sno,
            meta={"student_no": sno, "domain": DOMAIN_KR.get(key, key)},
        )
    )


async def _save(session, model, tenant_id, sno, values, key, user):
    await _ensure_student(session, tenant_id, sno)
    await _upsert(session, model, tenant_id, sno, values)
    _audit(session, tenant_id, user, "STUDENT_RECORD_UPDATE", sno, key)
    return {"ok": True, "recalc": await _recalc(session, tenant_id, key, user)}


async def _clear(session, model, tenant_id, sno, key, user):
    await session.execute(
        delete(model).where(model.tenant_id == tenant_id, model.student_no == sno)
    )
    _audit(session, tenant_id, user, "STUDENT_RECORD_DELETE", sno, key)
    return {"ok": True, "recalc": await _recalc(session, tenant_id, key, user)}


# ── per-domain PUT (upsert) + DELETE (clear) ────────────────────────────────
@router.put("/{sno}/visa")
async def put_visa(sno: str, body: VisaIn, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    from api.routers.visa import EXT_STATUSES

    if body.extension_status is not None and body.extension_status not in EXT_STATUSES:
        raise HTTPException(status_code=422, detail=f"extension_status must be one of {', '.join(sorted(EXT_STATUSES))}")
    values = body.model_dump()
    values["extension_applied"] = body.extension_status is not None
    return await _save(session, VisaRecord, tenant_id, sno, values, "visa", user)


@router.delete("/{sno}/visa")
async def del_visa(sno: str, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    return await _clear(session, VisaRecord, tenant_id, sno, "visa", user)


@router.put("/{sno}/illegal-stay")
async def put_illegal(sno: str, body: IllegalIn, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    return await _save(session, IllegalStayConfirmation, tenant_id, sno, body.model_dump(), "illegal-stay", user)


@router.delete("/{sno}/illegal-stay")
async def del_illegal(sno: str, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    return await _clear(session, IllegalStayConfirmation, tenant_id, sno, "illegal-stay", user)


@router.put("/{sno}/dropout")
async def put_dropout(sno: str, body: DropoutIn, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    return await _save(session, DropoutRecord, tenant_id, sno, body.model_dump(), "dropout", user)


@router.delete("/{sno}/dropout")
async def del_dropout(sno: str, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    return await _clear(session, DropoutRecord, tenant_id, sno, "dropout", user)


@router.put("/{sno}/tuition")
async def put_tuition(sno: str, body: TuitionIn, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    return await _save(session, TuitionRecord, tenant_id, sno, body.model_dump(), "tuition", user)


@router.delete("/{sno}/tuition")
async def del_tuition(sno: str, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    return await _clear(session, TuitionRecord, tenant_id, sno, "tuition", user)


@router.put("/{sno}/law-education")
async def put_law(sno: str, body: LawEduIn, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    return await _save(session, LawEducationCompletion, tenant_id, sno, body.model_dump(), "law-education", user)


@router.delete("/{sno}/law-education")
async def del_law(sno: str, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    return await _clear(session, LawEducationCompletion, tenant_id, sno, "law-education", user)


@router.put("/{sno}/topik")
async def put_topik(sno: str, body: TopikIn, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    if body.applicant_type not in {"NEW", "ENROLLED"}:
        raise HTTPException(status_code=422, detail="applicant_type must be NEW or ENROLLED")
    return await _save(session, TopikScore, tenant_id, sno, body.model_dump(), "topik", user)


@router.delete("/{sno}/topik")
async def del_topik(sno: str, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    return await _clear(session, TopikScore, tenant_id, sno, "topik", user)


@router.put("/{sno}/attendance")
async def put_attendance(sno: str, body: AttendanceIn, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    return await _save(session, AttendanceRecord, tenant_id, sno, body.model_dump(), "attendance", user)


@router.delete("/{sno}/attendance")
async def del_attendance(sno: str, session=Depends(get_db), tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)):
    return await _clear(session, AttendanceRecord, tenant_id, sno, "attendance", user)
