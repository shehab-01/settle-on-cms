"""Admin/ops endpoints: recalc-all and tenant data reset.

Phase 1-A has no auth; these are tenant-scoped via the demo resolver. reset is
destructive and requires ?confirm=yes.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.services.summary import (
    certification_summary,
    recalc_all,
    reset_tenant_data,
)
from database import get_db

router = APIRouter(prefix="/admin", tags=["admin"])

EVAL_YEAR = 2026


@router.post("/recalc-all")
async def post_recalc_all(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    ran = await recalc_all(session, tenant_id=tenant_id, eval_year=EVAL_YEAR)
    summary = await certification_summary(session, tenant_id=tenant_id, eval_year=EVAL_YEAR)
    return {"recalculated": ran, "summary": summary}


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
