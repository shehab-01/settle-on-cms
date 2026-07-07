"""Dropout endpoints.

GET /dropout/list — 탈락 학생 명단: every dropout record joined to its student
                    (DropoutRow[]). This IS the full set for this list.
GET /dropout/risk — 위험 예측 명단: enrolled students flagged by low attendance,
                    the in-scope Phase-1A dropout signal (DropoutRiskRow[]).

Note: 학사경고 (academic-warning count) is not tracked in Phase 1-A, so `warnings`
is reported as 0; the risk band is driven by attendance rate alone.
"""

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from database import get_db
from models.domain import AttendanceRecord, DropoutRecord, Student

router = APIRouter(prefix="/dropout", tags=["dropout"])

ATT_WATCH = 85  # attendance below this % lands a student on the risk watchlist


class DropoutRow(BaseModel):
    id: str
    name: str
    nation: str
    dept: str
    date: str
    reason: str
    tone: str


class DropoutRiskRow(BaseModel):
    id: str
    name: str
    attendance: int
    warnings: int
    level: str
    tone: str


def _fmt(d: date) -> str:
    return d.strftime("%Y.%m.%d")


def _reason_tone(reason: str) -> str:
    if "자퇴" in reason:
        return "slate"
    if "제적" in reason:
        return "orange"
    return "blue"


def _risk_band(rate: float) -> tuple[str, str]:
    if rate < 60:
        return "고위험", "red"
    if rate < 75:
        return "중위험", "amber"
    return "관찰필요", "orange"


@router.get("/list", response_model=list[DropoutRow])
async def get_dropout_list(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[DropoutRow]:
    stmt = (
        select(Student, DropoutRecord)
        .join(
            DropoutRecord,
            and_(
                DropoutRecord.tenant_id == Student.tenant_id,
                DropoutRecord.student_no == Student.student_no,
            ),
        )
        .where(Student.tenant_id == tenant_id)
        .order_by(DropoutRecord.dropout_date.desc())
    )
    rows: list[DropoutRow] = []
    for student, d in (await session.execute(stmt)).all():
        reason = d.reason or d.dropout_type or ""
        rows.append(
            DropoutRow(
                id=student.student_no,
                name=student.name,
                nation=student.nationality or "",
                dept=student.department or "",
                date=_fmt(d.dropout_date),
                reason=reason,
                tone=_reason_tone(reason),
            )
        )
    return rows


@router.get("/risk", response_model=list[DropoutRiskRow])
async def get_dropout_risk(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[DropoutRiskRow]:
    stmt = (
        select(Student, AttendanceRecord)
        .join(
            AttendanceRecord,
            and_(
                AttendanceRecord.tenant_id == Student.tenant_id,
                AttendanceRecord.student_no == Student.student_no,
            ),
        )
        .where(
            Student.tenant_id == tenant_id,
            Student.academic_status == "ENROLLED",
            AttendanceRecord.attendance_rate < ATT_WATCH,
        )
        .order_by(AttendanceRecord.attendance_rate.asc())
    )
    rows: list[DropoutRiskRow] = []
    for student, a in (await session.execute(stmt)).all():
        rate = float(a.attendance_rate)
        level, tone = _risk_band(rate)
        rows.append(
            DropoutRiskRow(
                id=student.student_no,
                name=student.name,
                attendance=round(rate),
                warnings=0,  # 학사경고 not tracked in Phase 1-A
                level=level,
                tone=tone,
            )
        )
    return rows
