"""Illegal-stay endpoints.

GET /illegal-stay/risk — the 위험군 명단 (Risk Group Roster): confirmed overstays
(red) + students nearing visa expiry (amber). Matches IllegalRiskRow[].
"""

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.schemas import IllegalRiskRow, Pill
from database import get_db
from models.domain import IllegalStayConfirmation, Student, VisaRecord

router = APIRouter(prefix="/illegal-stay", tags=["illegal-stay"])

NEAR_EXPIRY_DAYS = 60  # amber window for the risk roster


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

    # Near-expiry (amber), excluding anyone already confirmed.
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
            VisaRecord.expiry_date >= today,
            VisaRecord.expiry_date <= cutoff,
        )
        .order_by(VisaRecord.expiry_date.asc())
    )
    for student, visa in (await session.execute(amber_stmt)).all():
        if student.student_no in confirmed:
            continue
        dday = (visa.expiry_date - today).days
        rows.append(
            IllegalRiskRow(
                id=student.student_no,
                name=student.name,
                nation=student.nationality or "",
                visa=student.visa_type or "",
                expDate=_fmt(visa.expiry_date),
                expDateDanger=False,
                status=Pill(label=f"체류만료임박({dday}일)", tone="amber"),
            )
        )

    return rows
