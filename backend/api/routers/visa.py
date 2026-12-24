"""Visa endpoints.

GET /visa/list   — 비자유형별 명단 (all students' current visa). VisaListRow[].
GET /visa/expire — 만료 임박 (expiry within 90 days), bucketed. VisaExpireRow[].
GET /visa/flow   — 전환 흐름 chart (change requests grouped by from→to).
CRUD /visa/changes — 비자 변경 예정 workflow (visa_change_requests).
GET /visa/extension    — 체류연장 신청현황 (KPI + rows from visa_records).
GET /visa/appointments — 출입국 방문예약 현황.
PATCH /visa/student/{sno} — per-student extension/appointment workflow fields
(비자유형·만료일 자체는 PUT /students/{sno}/visa 또는 VISA 엑셀 업로드).
"""

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from api.schemas import Pill, VisaExpireRow, VisaListRow
from api.services.years import on_roster
from database import get_db
from models.domain import Student, VisaChangeRequest, VisaRecord
from models.foundation import AuditLog, User

router = APIRouter(prefix="/visa", tags=["visa"])

EXPIRE_WINDOW_DAYS = 90


class VisaTypeCount(BaseModel):
    type: str
    count: int


class VisaSummary(BaseModel):
    total: int
    by_type: list[VisaTypeCount]


@router.get("/summary", response_model=VisaSummary)
async def get_visa_summary(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> VisaSummary:
    """비자유형 분포 — 재적 (재학·휴학) student counts grouped by visa type (from the roster); students who
    graduated, withdrew or were expelled no longer hold the school's visa."""
    rows = (
        await session.execute(
            select(Student.visa_type, func.count())
            .where(Student.tenant_id == tenant_id, Student.academic_status.in_(("ENROLLED", "LEAVE")))
            .group_by(Student.visa_type)
        )
    ).all()
    by_type = sorted(
        (VisaTypeCount(type=(vt or "미지정"), count=int(n)) for vt, n in rows),
        key=lambda x: x.count,
        reverse=True,
    )
    return VisaSummary(total=sum(x.count for x in by_type), by_type=by_type)


def _fmt(d: date) -> str:
    return d.strftime("%Y.%m.%d")


def _tone(dday: int) -> str:
    if dday <= 30:
        return "red"
    if dday <= 60:
        return "orange"
    return "amber"


def _join_students_visa(tenant_id):
    return (
        select(Student, VisaRecord)
        .join(
            VisaRecord,
            and_(
                VisaRecord.tenant_id == Student.tenant_id,
                VisaRecord.student_no == Student.student_no,
            ),
        )
        .where(Student.tenant_id == tenant_id)
    )


@router.get("/list", response_model=list[VisaListRow])
async def get_visa_list(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[VisaListRow]:
    stmt = _join_students_visa(tenant_id).order_by(VisaRecord.expiry_date.asc())
    return [
        VisaListRow(
            id=student.student_no,
            name=student.name,
            nation=student.nationality or "",
            visa=visa.visa_type or "",
            expDate=_fmt(visa.expiry_date),
        )
        for student, visa in (await session.execute(stmt)).all()
    ]


@router.get("/expire", response_model=list[VisaExpireRow])
async def get_visa_expire_list(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[VisaExpireRow]:
    today = date.today()
    cutoff = today + timedelta(days=EXPIRE_WINDOW_DAYS)
    stmt = (
        _join_students_visa(tenant_id)
        # 재적 students only; an expired visa stays on the list (negative dday) until it is renewed
        .where(Student.academic_status.in_(("ENROLLED", "LEAVE")), VisaRecord.expiry_date <= cutoff)
        .order_by(VisaRecord.expiry_date.asc())
    )
    rows: list[VisaExpireRow] = []
    for student, visa in (await session.execute(stmt)).all():
        dday = (visa.expiry_date - today).days
        rows.append(
            VisaExpireRow(
                id=student.student_no,
                name=student.name,
                visa=visa.visa_type or "",
                expDate=_fmt(visa.expiry_date),
                dday=dday,
                tone=_tone(dday),
            )
        )
    return rows


# ── 비자 변경 예정 (visa_change_requests) ────────────────────────────────────
CHANGE_STATUSES = {"PREPARING", "SUBMITTED", "APPROVED", "REJECTED"}
CHANGE_PILL = {
    "PREPARING": Pill(label="서류준비중", tone="amber"),
    "SUBMITTED": Pill(label="접수완료", tone="blue"),
    "APPROVED": Pill(label="승인완료", tone="green"),
    "REJECTED": Pill(label="반려", tone="red"),
}


class FlowBar(BaseModel):
    label: str
    value: int


@router.get("/flow", response_model=list[FlowBar])
async def get_visa_flow(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[FlowBar]:
    """전환 흐름 — change requests grouped by from→to (rejected ones excluded)."""
    rows = (
        await session.execute(
            select(VisaChangeRequest.from_visa, VisaChangeRequest.to_visa, func.count())
            .where(
                VisaChangeRequest.tenant_id == tenant_id,
                on_roster(VisaChangeRequest),
                VisaChangeRequest.status != "REJECTED",
            )
            .group_by(VisaChangeRequest.from_visa, VisaChangeRequest.to_visa)
        )
    ).all()
    bars = [
        FlowBar(label=f"{f or '?'}→{t}", value=int(n)) for f, t, n in rows
    ]
    return sorted(bars, key=lambda b: b.value, reverse=True)


class ChangeRow(BaseModel):
    id: str            # request uuid
    sno: str
    name: str
    cur: str
    next: str
    date: str          # planned date "YYYY.MM.DD" or "-"
    status: Pill
    statusCode: str


class ChangeCreate(BaseModel):
    student_no: str = Field(min_length=1)
    to_visa: str = Field(min_length=1)
    from_visa: str | None = None
    planned_date: date | None = None
    status: str = "PREPARING"


class ChangeUpdate(BaseModel):
    to_visa: str | None = None
    from_visa: str | None = None
    planned_date: date | None = None
    status: str | None = None


def _change_row(req: VisaChangeRequest, name: str | None) -> ChangeRow:
    return ChangeRow(
        id=str(req.id),
        sno=req.student_no,
        name=name or "-",
        cur=req.from_visa or "-",
        next=req.to_visa,
        date=_fmt(req.planned_date) if req.planned_date else "-",
        status=CHANGE_PILL.get(req.status, Pill(label=req.status, tone="slate")),
        statusCode=req.status,
    )


@router.get("/changes", response_model=list[ChangeRow])
async def list_visa_changes(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[ChangeRow]:
    rows = (
        await session.execute(
            select(VisaChangeRequest, Student.name)
            .join(
                Student,
                and_(
                    Student.tenant_id == VisaChangeRequest.tenant_id,
                    Student.student_no == VisaChangeRequest.student_no,
                ),
            )
            .where(VisaChangeRequest.tenant_id == tenant_id)
            .order_by(VisaChangeRequest.planned_date.asc().nulls_last())
        )
    ).all()
    return [_change_row(req, name) for req, name in rows]


@router.post("/changes", response_model=ChangeRow, status_code=201)
async def create_visa_change(
    body: ChangeCreate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> ChangeRow:
    if body.status not in CHANGE_STATUSES:
        raise HTTPException(status_code=422, detail="invalid status")
    student = await session.scalar(
        select(Student).where(
            Student.tenant_id == tenant_id, Student.student_no == body.student_no
        )
    )
    if student is None:
        raise HTTPException(
            status_code=404, detail=f"학번 {body.student_no} 학생을 찾을 수 없습니다."
        )

    from_visa = body.from_visa
    if not from_visa:
        visa = await session.scalar(
            select(VisaRecord).where(
                VisaRecord.tenant_id == tenant_id,
                VisaRecord.student_no == body.student_no,
            )
        )
        from_visa = (visa.visa_type if visa else None) or student.visa_type

    req = VisaChangeRequest(
        tenant_id=tenant_id,
        student_no=body.student_no,
        from_visa=from_visa,
        to_visa=body.to_visa,
        planned_date=body.planned_date,
        status=body.status,
    )
    session.add(req)
    await session.flush()
    session.add(
        AuditLog(
            tenant_id=tenant_id, actor_user_id=user.id, action="VISA_CHANGE_CREATE",
            target_type="visa_change_requests", target_id=str(req.id),
            meta={"student_no": req.student_no, "student_name": student.name,
                  "from_visa": req.from_visa, "to_visa": req.to_visa},
        )
    )
    return _change_row(req, student.name)


async def _get_change(session, tenant_id, change_id: uuid.UUID) -> VisaChangeRequest:
    req = await session.scalar(
        select(VisaChangeRequest).where(
            VisaChangeRequest.tenant_id == tenant_id, VisaChangeRequest.id == change_id
        )
    )
    if req is None:
        raise HTTPException(status_code=404, detail="변경 예정 건을 찾을 수 없습니다.")
    return req


@router.patch("/changes/{change_id}", response_model=ChangeRow)
async def update_visa_change(
    change_id: uuid.UUID,
    body: ChangeUpdate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> ChangeRow:
    if body.status is not None and body.status not in CHANGE_STATUSES:
        raise HTTPException(status_code=422, detail="invalid status")
    req = await _get_change(session, tenant_id, change_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(req, field, value)
    await session.flush()
    session.add(
        AuditLog(
            tenant_id=tenant_id, actor_user_id=user.id, action="VISA_CHANGE_UPDATE",
            target_type="visa_change_requests", target_id=str(req.id),
            meta={"student_no": req.student_no, "from_visa": req.from_visa,
                  "to_visa": req.to_visa, "status": req.status},
        )
    )
    name = await session.scalar(
        select(Student.name).where(
            Student.tenant_id == tenant_id, Student.student_no == req.student_no
        )
    )
    return _change_row(req, name)


@router.delete("/changes/{change_id}", status_code=204)
async def delete_visa_change(
    change_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> None:
    req = await _get_change(session, tenant_id, change_id)
    await session.delete(req)
    session.add(
        AuditLog(
            tenant_id=tenant_id, actor_user_id=user.id, action="VISA_CHANGE_DELETE",
            target_type="visa_change_requests", target_id=str(change_id),
            meta={"student_no": req.student_no, "to_visa": req.to_visa},
        )
    )


# ── 체류연장 신청현황 (visa_records.extension_*) ─────────────────────────────
EXTENSION_WINDOW_DAYS = 180   # rows: expiry within this window OR any extension activity
EXTENSION_URGENT_DAYS = 90    # 미신청(만료임박) KPI cutoff

EXT_STATUSES = {"APPLIED", "REVIEWING", "APPROVED", "REJECTED"}
EXT_PILL = {
    None: Pill(label="미신청", tone="red"),
    "APPLIED": Pill(label="신청완료", tone="blue"),
    "REVIEWING": Pill(label="심사중", tone="amber"),
    "APPROVED": Pill(label="승인완료", tone="green"),
    "REJECTED": Pill(label="반려", tone="red"),
}


class ExtensionRow(BaseModel):
    id: str            # student_no
    name: str
    visa: str
    expDate: str
    applyDate: str
    status: Pill
    statusCode: str    # "" | APPLIED | REVIEWING | APPROVED | REJECTED


class ExtensionSummary(BaseModel):
    applied: int       # 신청 완료 (신청 이력 있음)
    reviewing: int     # 심사 중
    notApplied: int    # 미신청 + 만료 90일 이내 (not yet expired)
    expired: int = 0   # 미신청 + 체류기간 경과
    rows: list[ExtensionRow]


@router.get("/extension", response_model=ExtensionSummary)
async def get_extension_status(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> ExtensionSummary:
    today = date.today()
    cutoff = today + timedelta(days=EXTENSION_WINDOW_DAYS)
    stmt = (
        _join_students_visa(tenant_id)
        .where(
            (VisaRecord.expiry_date <= cutoff) | (VisaRecord.extension_applied.is_(True))
        )
        .order_by(VisaRecord.expiry_date.asc())
    )
    applied = reviewing = not_applied = expired = 0
    rows: list[ExtensionRow] = []
    for student, visa in (await session.execute(stmt)).all():
        status = visa.extension_status if visa.extension_applied else None
        if visa.extension_applied:
            applied += 1
            if status == "REVIEWING":
                reviewing += 1
        elif visa.expiry_date < today:
            expired += 1
        elif visa.expiry_date <= today + timedelta(days=EXTENSION_URGENT_DAYS):
            not_applied += 1
        rows.append(
            ExtensionRow(
                id=student.student_no,
                name=student.name,
                visa=visa.visa_type or "",
                expDate=_fmt(visa.expiry_date),
                applyDate=_fmt(visa.extension_apply_date) if visa.extension_apply_date else "-",
                status=EXT_PILL.get(status, EXT_PILL[None]),
                statusCode=status or "",
            )
        )
    return ExtensionSummary(
        applied=applied, reviewing=reviewing, notApplied=not_applied, expired=expired, rows=rows
    )


# ── 출입국 방문예약 현황 (visa_records.appointment_*) ────────────────────────
APPOINTMENT_URGENT_DAYS = 30


class AppointmentRow(BaseModel):
    id: str            # student_no
    name: str
    reason: str
    datetime: str      # appointment date or "예약 필요"
    org: str
    status: Pill
    booked: bool


@router.get("/appointments", response_model=list[AppointmentRow])
async def get_appointments(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[AppointmentRow]:
    """예약 확정 rows + 만료 30일 이내인데 예약이 없는 학생 (예약 필요)."""
    today = date.today()
    urgent_cutoff = today + timedelta(days=APPOINTMENT_URGENT_DAYS)
    stmt = (
        _join_students_visa(tenant_id)
        .where(
            VisaRecord.appointment_at.is_not(None)
            | and_(
                VisaRecord.expiry_date >= today,
                VisaRecord.expiry_date <= urgent_cutoff,
                func.coalesce(VisaRecord.extension_status, "") != "APPROVED",
            )
        )
        .order_by(VisaRecord.appointment_at.asc().nulls_last(), VisaRecord.expiry_date.asc())
    )
    rows: list[AppointmentRow] = []
    for student, visa in (await session.execute(stmt)).all():
        booked = visa.appointment_at is not None
        rows.append(
            AppointmentRow(
                id=student.student_no,
                name=student.name,
                reason=visa.appointment_reason
                or ("체류기간 연장" if booked else "체류기간 연장(긴급)"),
                datetime=_fmt(visa.appointment_at) if booked else "예약 필요",
                org=visa.appointment_org or "-",
                status=Pill(label="예약확정", tone="blue")
                if booked
                else Pill(label="예약 미완료", tone="red"),
                booked=booked,
            )
        )
    return rows


# ── per-student workflow fields ──────────────────────────────────────────────
class VisaWorkflowPatch(BaseModel):
    """연장·예약 workflow fields. extension_status=null → 미신청으로 초기화."""

    extension_status: str | None = None
    extension_apply_date: date | None = None
    appointment_at: date | None = None
    appointment_reason: str | None = None
    appointment_org: str | None = None


@router.patch("/student/{student_no}")
async def patch_visa_workflow(
    student_no: str,
    body: VisaWorkflowPatch,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
):
    values = body.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=422, detail="변경할 필드가 없습니다.")
    if "extension_status" in values and values["extension_status"] is not None \
            and values["extension_status"] not in EXT_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"extension_status must be one of {', '.join(sorted(EXT_STATUSES))}",
        )
    visa = await session.scalar(
        select(VisaRecord).where(
            VisaRecord.tenant_id == tenant_id, VisaRecord.student_no == student_no
        )
    )
    if visa is None:
        raise HTTPException(
            status_code=404,
            detail=f"학번 {student_no}의 비자 정보가 없습니다. 먼저 비자(체류만료일)를 입력하세요.",
        )
    for field, value in values.items():
        setattr(visa, field, value)
    if "extension_status" in values:
        visa.extension_applied = values["extension_status"] is not None
    await session.flush()
    session.add(
        AuditLog(
            tenant_id=tenant_id, actor_user_id=user.id, action="STUDENT_RECORD_UPDATE",
            target_type="students", target_id=student_no,
            meta={"student_no": student_no, "domain": "비자"},
        )
    )
    return {"ok": True}
