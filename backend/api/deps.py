"""Request dependencies.

Phase 1-A has no login yet, so `get_current_tenant_id` resolves the single demo
tenant (Gangseo). When Google OAuth lands, this becomes "the logged-in user's
tenant_id" and every router keeps working unchanged.
"""

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.foundation import Tenant

DEMO_TENANT_SLUG = "gangseo"


async def get_current_tenant_id(session: AsyncSession = Depends(get_db)):
    tenant_id = await session.scalar(
        select(Tenant.id).where(Tenant.slug == DEMO_TENANT_SLUG)
    )
    if tenant_id is None:
        raise HTTPException(
            status_code=503,
            detail=f"Demo tenant '{DEMO_TENANT_SLUG}' not seeded. Run seeds/demo_gangseo.py.",
        )
    return tenant_id
