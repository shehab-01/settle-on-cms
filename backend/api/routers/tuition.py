"""Tuition endpoints.

GET /tuition/list — 장학금 과다수혜자 명단: form (6) rows counted in the v2.3 등록금 부담률 (소명 후) whose
                    실부담률 = (고지액 − 반영 장학금) ÷ 고지액 is under ``below`` % (default 30; decision #126).
                    Amounts are returned in 만원 (10,000 won) to match the UI.
"""

from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.services import ieqas_lists
from database import get_db
from models.foundation import Tenant

router = APIRouter(prefix="/tuition", tags=["tuition"])

MANWON = Decimal(10000)


class TuitionRow(BaseModel):
    id: str
    name: str
    nation: str
    semester: str      # "2025-2"
    paid: int          # 고지액, 만원
    scholarship: int   # 반영 장학금, 만원
    burden: int        # 실부담률 %


def _round(x: Decimal) -> int:
    return int(x.quantize(Decimal(1), rounding=ROUND_HALF_UP))


@router.get("/list", response_model=list[TuitionRow])
async def get_tuition_list(
    below: int = Query(30, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[TuitionRow]:
    snap = await ieqas_lists.snapshot(session, await session.get(Tenant, tenant_id))
    students = snap.data.students
    rows: list[TuitionRow] = []
    for r, pct in ieqas_lists.tuition_overaid(snap, below):
        s = students.get(r.student_no)
        rows.append(TuitionRow(
            id=r.student_no, name=s.name if s else "", nation=s.nationality if s else "", semester=r.semester,
            paid=_round(Decimal(r.billed_amount) / MANWON), scholarship=_round(Decimal(r.counted_scholarship) / MANWON),
            burden=_round(pct),
        ))
    return rows
