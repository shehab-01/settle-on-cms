"""Visa endpoints.

GET /visa/list   — 비자유형별 명단 (all students' current visa). VisaListRow[].
GET /visa/expire — 만료 임박 (expiry within 90 days), bucketed. VisaExpireRow[].
"""

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.schemas import VisaExpireRow, VisaListRow
from database import get_db
from models.domain import Student, VisaRecord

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
    """비자유형 분포 — student counts grouped by visa type (from the roster)."""
    rows = (
        await session.execute(
            select(Student.visa_type, func.count())
            .where(Student.tenant_id == tenant_id)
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
        .where(VisaRecord.expiry_date >= today, VisaRecord.expiry_date <= cutoff)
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
