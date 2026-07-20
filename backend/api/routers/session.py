"""Session identity endpoint.

  GET /auth/me → the signed-in user (any status) for frontend hydration.

Re-homed from the deleted routers/auth.py in Phase 2: the CMS's own Google/session
auth was torn out, but the frontend still hydrates identity from /auth/me. Identity
now comes solely from the IEQAS token (verified in api/ieqas_auth.py, consumed by
get_current_user in api/deps.py).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_user
from database import get_db
from models.foundation import Tenant, User

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me")
async def me(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    tenant_name = None
    tenant_slug = None
    if user.tenant_id:
        row = (
            await session.execute(
                select(Tenant.name, Tenant.settleon_key).where(
                    Tenant.id == user.tenant_id
                )
            )
        ).first()
        if row is not None:
            tenant_name, tenant_slug = row
    return {
        "id": str(user.id),
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "status": user.status,
        "tenant_id": str(user.tenant_id) if user.tenant_id else None,
        "tenant_name": tenant_name,
        # settleon_key is the URL slug (e.g. "gangseo"). Display/UX only — the
        # ieqas_token cookie's tkey is the real tenant-scoping authority.
        "tenant_slug": tenant_slug,
    }
