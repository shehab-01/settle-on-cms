"""GET /targets — the live counts the 알림 발송 screens offer as targets (decision #126).

One call for every alert screen: 중도탈락 attendance bands, visa expiry bands, 불법체류 확인, 언어 미충족 (from the
v2.3 calculation), 법령 미이수, 장학금 과다수혜 (30% / 50%) and 재적 students per nationality.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.services import ieqas_lists
from database import get_db
from models.foundation import Tenant

router = APIRouter(prefix="/targets", tags=["targets"])


@router.get("")
async def get_targets(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)) -> dict:
    snap = await ieqas_lists.snapshot(session, await session.get(Tenant, tenant_id))
    unmet = ieqas_lists.lang_unmet(snap)
    students = {r.student_no for _, r in unmet}
    below = {r.student_no for _, r in unmet if ieqas_lists.has_score_below(r)}
    return {
        "dropout_risk": await ieqas_lists.attendance_risk_counts(session, tenant_id),
        "visa": await ieqas_lists.visa_counts(session, tenant_id),
        "illegal": await ieqas_lists.illegal_count(session, tenant_id),
        "lang": {
            "total": len(students),
            "new": len({r.student_no for k, r in unmet if k == "new"}),
            "enrolled": len({r.student_no for k, r in unmet if k == "enrolled"}),
            "below": len(below),
            "no_score": len(students - below),
        },
        "law_unfinished": len(ieqas_lists.law_unfinished(snap)),
        "tuition": {str(pct): len({r.student_no for r, _ in ieqas_lists.tuition_overaid(snap, pct)})
                    for pct in (30, 50)},
        "nations": [{"nation": n, "count": c} for n, c in await ieqas_lists.current_by_nation(session, tenant_id)],
    }
