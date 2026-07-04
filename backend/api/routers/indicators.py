"""Certification summary endpoint — the 5개 지표 종합 "are we certified?" view."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.services.summary import certification_summary
from database import get_db

router = APIRouter(prefix="/indicators", tags=["indicators"])

EVAL_YEAR = 2026


@router.get("/summary")
async def get_summary(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    return await certification_summary(session, tenant_id=tenant_id, eval_year=EVAL_YEAR)
