"""Language endpoints.

GET /language/list — 언어능력 미충족 명단: each 언어 신입·재학 row of the v2.3 calculation that is in the 소명 후
                     population and does not count, with SettleOn's reason (decision #126). A student who is
                     in both populations and meets neither appears once per 구분.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.services import ieqas_lists
from database import get_db
from models.foundation import Tenant

router = APIRouter(prefix="/language", tags=["language"])

NO_SCORE = "인정되는 성적·소명 없음"


class LangRow(BaseModel):
    id: str
    name: str
    type: str          # 신입생 | 재학생
    isNew: bool
    dept: str
    reason: str        # why the row does not count (SettleOn's notes)
    hasScore: bool     # sat a test below the standard (vs. no usable score)


@router.get("/list", response_model=list[LangRow])
async def get_language_list(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[LangRow]:
    snap = await ieqas_lists.snapshot(session, await session.get(Tenant, tenant_id))
    students = snap.data.students
    rows: list[LangRow] = []
    for key, r in ieqas_lists.lang_unmet(snap):
        s = students.get(r.student_no)
        rows.append(LangRow(
            id=r.student_no, name=s.name if s else "", type="신입생" if key == "new" else "재학생",
            isNew=key == "new", dept=s.department if s else "", reason=" · ".join(r.notes) or NO_SCORE,
            hasScore=ieqas_lists.has_score_below(r),
        ))
    return sorted(rows, key=lambda x: (not x.isNew, x.id))
