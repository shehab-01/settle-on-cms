"""Tuition endpoints.

GET /tuition/list — 명단 조회: every tuition record joined to its student, with
                    per-student 실부담률 (net burden = (paid - scholarship)/paid).
                    Amounts are returned in 만원 (10,000 won) to match the UI.

The certification indicator itself (avg foreign / avg domestic) is computed by
the recalc engine; this list is the underlying per-student roster.
"""

from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from database import get_db
from models.domain import Student, TuitionRecord

router = APIRouter(prefix="/tuition", tags=["tuition"])

MANWON = Decimal(10000)


class TuitionRow(BaseModel):
    id: str
    name: str
    nation: str
    paid: int          # 고지액 (없으면 납입액), 만원
    scholarship: int   # 만원
    burden: int        # 실부담률 %


@router.get("/list", response_model=list[TuitionRow])
async def get_tuition_list(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[TuitionRow]:
    stmt = (
        select(Student, TuitionRecord)
        .join(
            TuitionRecord,
            and_(
                TuitionRecord.tenant_id == Student.tenant_id,
                TuitionRecord.student_no == Student.student_no,
            ),
        )
        .where(Student.tenant_id == tenant_id)
        .order_by(Student.student_no)
    )
    rows: list[TuitionRow] = []
    for student, t in (await session.execute(stmt)).all():
        # 고지액 (v2.3 form 6, WO-13 '납입액→고지액'); rows uploaded before v2.3 only have 납입액
        paid = Decimal(t.billed_amount if t.billed_amount is not None else (t.tuition_paid or 0))
        schol = Decimal(t.scholarship or 0)
        net = paid - schol
        burden = int((net / paid * 100).to_integral_value()) if paid else 0
        rows.append(
            TuitionRow(
                id=student.student_no,
                name=student.name,
                nation=student.nationality or "",
                paid=int((paid / MANWON).to_integral_value()),
                scholarship=int((schol / MANWON).to_integral_value()),
                burden=burden,
            )
        )
    return rows
