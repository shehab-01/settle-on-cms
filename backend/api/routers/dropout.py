"""Dropout endpoints.

GET /dropout/list         — 탈락 학생 명단: the students the v2.3 roster recount counts as dropped (자퇴·제적 in
                            the window), with each one's C-1 소명 (decision #126). DropoutRow[].
GET /dropout/risk         — 위험 예측 명단: 재학 students flagged by low attendance (form 4). DropoutRiskRow[].
GET /dropout/risk/summary — the band counts above the list (고위험·중위험·관찰필요·정상).

Note: 학사경고 (academic-warning count) is not tracked in Phase 1-A, so `warnings`
is reported as 0; the risk band is driven by attendance rate alone.
"""

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.services import ieqas_lists
from database import get_db
from ieqas.domain import EnrollmentStatus
from models.domain import AttendanceRecord, Student
from models.foundation import Tenant

router = APIRouter(prefix="/dropout", tags=["dropout"])

_STATUS = {EnrollmentStatus.WITHDRAWN: ("자퇴", "slate"), EnrollmentStatus.EXPELLED: ("제적", "orange")}


class DropoutRow(BaseModel):
    id: str
    name: str
    nation: str
    dept: str
    date: str
    reason: str
    tone: str
    claim: str = ""        # C-1 소명: "" | "인정 · 1" | "미인정 · 3"
    claimTone: str = "slate"


class DropoutRiskRow(BaseModel):
    id: str
    name: str
    attendance: int
    warnings: int
    level: str
    tone: str


class DropoutRiskSummary(BaseModel):
    high: int
    mid: int
    watch: int
    normal: int


def _fmt(d: date | None) -> str:
    return d.strftime("%Y.%m.%d") if d else "-"


@router.get("/list", response_model=list[DropoutRow])
async def get_dropout_list(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[DropoutRow]:
    snap = await ieqas_lists.snapshot(session, await session.get(Tenant, tenant_id))
    rows: list[DropoutRow] = []
    for d in ieqas_lists.dropped_students(snap):
        s = d.student
        reason, tone = _STATUS.get(s.enrollment_status, (s.enrollment_status or "", "slate"))
        claim, claim_tone = "", "slate"
        if d.claim is not None:
            claim = f"{'인정' if d.claim.counted else '미인정'} · {d.claim.code}"
            claim_tone = "green" if d.claim.counted else "red"
        rows.append(DropoutRow(id=s.student_no, name=s.name, nation=s.nationality, dept=s.department,
                               date=_fmt(s.status_changed_on), reason=reason, tone=tone,
                               claim=claim, claimTone=claim_tone))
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
            AttendanceRecord.attendance_rate < ieqas_lists.ATT_WATCH,
        )
        .order_by(AttendanceRecord.attendance_rate.asc())
    )
    rows: list[DropoutRiskRow] = []
    for student, a in (await session.execute(stmt)).all():
        rate = float(a.attendance_rate)
        level, tone = ieqas_lists.attendance_band(rate)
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


@router.get("/risk/summary", response_model=DropoutRiskSummary)
async def get_dropout_risk_summary(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> DropoutRiskSummary:
    return DropoutRiskSummary(**await ieqas_lists.attendance_risk_counts(session, tenant_id))
