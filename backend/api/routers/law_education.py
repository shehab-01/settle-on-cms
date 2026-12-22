"""Law-education endpoints.

GET /law-education/list — 미이수 학생 명단: the v2.3 법령 population (재학 on the option's basis date) minus the
                          students counted 소명 후, with why a participation did not count (decision #126).
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.services import ieqas_lists
from database import get_db
from models.foundation import Tenant

router = APIRouter(prefix="/law-education", tags=["law-education"])


class LaweduRow(BaseModel):
    id: str
    name: str
    nation: str
    completed: bool
    reason: str  # "참여 기록 없음" or why the participation did not count


@router.get("/list", response_model=list[LaweduRow])
async def get_lawedu_list(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[LaweduRow]:
    snap = await ieqas_lists.snapshot(session, await session.get(Tenant, tenant_id))
    students = snap.data.students
    rows: list[LaweduRow] = []
    for no, reasons in ieqas_lists.law_unfinished(snap):
        s = students.get(no)
        rows.append(LaweduRow(
            id=no, name=s.name if s else "", nation=s.nationality if s else "", completed=False,
            reason=("참여했으나 인정 안 됨: " + ", ".join(reasons)) if reasons else "참여 기록 없음",
        ))
    return rows
