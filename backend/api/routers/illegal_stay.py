"""Illegal-stay endpoints.

GET /illegal-stay/risk   — the 위험군 명단 (Risk Group Roster): confirmed overstays (red), 재적 students whose
                           visa has already expired (red, 체류기간 경과) and students nearing visa expiry (amber).
                           Matches IllegalRiskRow[].
GET /illegal-stay/report — 신고 처리: the form (5) 불법체류 확인 records, with the 학적 step taken from the
                           student's 학적상태 (decision #126).
"""

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.schemas import IllegalRiskRow, Pill
from database import get_db
from models.domain import IllegalStayConfirmation, Student, VisaRecord

router = APIRouter(prefix="/illegal-stay", tags=["illegal-stay"])

NEAR_EXPIRY_DAYS = 60  # amber window for the risk roster
CURRENT = ("ENROLLED", "LEAVE")  # 재적: a student who left no longer holds the school's visa


def _fmt(d: date) -> str:
    return d.strftime("%Y.%m.%d")


@router.get("/risk", response_model=list[IllegalRiskRow])
async def get_illegal_risk_list(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[IllegalRiskRow]:
    today = date.today()
    rows: list[IllegalRiskRow] = []
    confirmed: set[str] = set()

    # Confirmed overstays (red). Use visa expiry for expDate if present, else the
    # confirmation date.
    confirmed_stmt = (
        select(Student, IllegalStayConfirmation, VisaRecord)
        .join(
            IllegalStayConfirmation,
            and_(
                IllegalStayConfirmation.tenant_id == Student.tenant_id,
                IllegalStayConfirmation.student_no == Student.student_no,
            ),
        )
        .outerjoin(
            VisaRecord,
            and_(
                VisaRecord.tenant_id == Student.tenant_id,
                VisaRecord.student_no == Student.student_no,
            ),
        )
        .where(
            Student.tenant_id == tenant_id,
            IllegalStayConfirmation.confirmed.is_(True),
        )
    )
    for student, conf, visa in (await session.execute(confirmed_stmt)).all():
        confirmed.add(student.student_no)
        exp = visa.expiry_date if visa is not None else conf.confirmed_date
        rows.append(
            IllegalRiskRow(
                id=student.student_no,
                name=student.name,
                nation=student.nationality or "",
                visa=student.visa_type or "",
                expDate=_fmt(exp),
                expDateDanger=True,
                status=Pill(label="불법체류확정", tone="red"),
            )
        )

    # Expired (red) or near-expiry (amber) visas of 재적 students, excluding anyone already confirmed.
    cutoff = today + timedelta(days=NEAR_EXPIRY_DAYS)
    amber_stmt = (
        select(Student, VisaRecord)
        .join(
            VisaRecord,
            and_(
                VisaRecord.tenant_id == Student.tenant_id,
                VisaRecord.student_no == Student.student_no,
            ),
        )
        .where(
            Student.tenant_id == tenant_id,
            Student.academic_status.in_(CURRENT),
            VisaRecord.expiry_date <= cutoff,
        )
        .order_by(VisaRecord.expiry_date.asc())
    )
    for student, visa in (await session.execute(amber_stmt)).all():
        if student.student_no in confirmed:
            continue
        dday = (visa.expiry_date - today).days
        expired = dday < 0
        rows.append(
            IllegalRiskRow(
                id=student.student_no,
                name=student.name,
                nation=student.nationality or "",
                visa=student.visa_type or "",
                expDate=_fmt(visa.expiry_date),
                expDateDanger=expired,
                status=(Pill(label=f"체류기간 경과({-dday}일)", tone="red") if expired
                        else Pill(label=f"체류만료임박({dday}일)", tone="amber")),
            )
        )

    return rows


class IllegalReportRow(BaseModel):
    id: str
    name: str
    nation: str
    confirmedDate: str
    staff: str
    status: Pill


_DONE = {"WITHDRAWN": "자퇴", "EXPELLED": "제적"}


@router.get("/report", response_model=list[IllegalReportRow])
async def get_illegal_report(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[IllegalReportRow]:
    """Form (5) holds 학번·확인일·담당자 only, so the step shown is the student's 학적: 자퇴·제적 = 학적 처리
    완료, otherwise 학적 처리 대기."""
    stmt = (
        select(IllegalStayConfirmation, Student)
        .outerjoin(Student, and_(Student.tenant_id == IllegalStayConfirmation.tenant_id,
                                 Student.student_no == IllegalStayConfirmation.student_no))
        .where(IllegalStayConfirmation.tenant_id == tenant_id, IllegalStayConfirmation.confirmed.is_(True))
        .order_by(IllegalStayConfirmation.confirmed_date.desc(), IllegalStayConfirmation.student_no)
    )
    rows: list[IllegalReportRow] = []
    for conf, student in (await session.execute(stmt)).all():
        done = _DONE.get(student.academic_status) if student is not None else None
        rows.append(IllegalReportRow(
            id=conf.student_no,
            name=student.name if student is not None else "",
            nation=(student.nationality or "") if student is not None else "",
            confirmedDate=_fmt(conf.confirmed_date),
            staff=conf.staff or "-",
            status=(Pill(label=f"학적 처리 완료 ({done})", tone="green") if done
                    else Pill(label="학적 처리 대기", tone="amber")),
        ))
    return rows
