"""Admin/ops endpoints: recalc-all and tenant data reset.

Phase 1-A has no auth; these are tenant-scoped via the demo resolver. reset is
destructive and requires ?confirm=yes.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from api.services.summary import (
    certification_summary,
    recalc_all,
    reset_tenant_data,
)
from database import get_db
from models.foundation import User

router = APIRouter(prefix="/admin", tags=["admin"])

from api.config import tenant_eval_year
from api.services.ieqas_recalc import recalculate_quietly


@router.post("/recalc-all")
async def post_recalc_all(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
):
    eval_year = await tenant_eval_year(session, tenant_id)
    ran = await recalc_all(
        session, tenant_id=tenant_id, eval_year=eval_year, actor_user_id=user.id
    )
    summary = await certification_summary(session, tenant_id=tenant_id, eval_year=eval_year)
    return {"recalculated": ran, "summary": summary, "ieqas": await recalculate_quietly(session, tenant_id)}


@router.post("/reset")
async def post_reset(
    confirm: str = "",
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    if confirm != "yes":
        raise HTTPException(
            status_code=400,
            detail=(
                "Destructive. Add ?confirm=yes to delete all uploaded + computed "
                "data for this tenant (keeps the tenant baseline and the rulebook)."
            ),
        )
    deleted = await reset_tenant_data(session, tenant_id=tenant_id)
    return {"reset": True, "deleted": deleted}
