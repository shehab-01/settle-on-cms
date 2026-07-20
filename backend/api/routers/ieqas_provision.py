"""Service-to-service tenant provisioning (SettleOn -> CMS).

  POST /ieqas/provision-tenant     (backend route; bare path)
  External callers hit https://.../api/ieqas/provision-tenant — Caddy's
  `handle_path /api/*` strips the /api prefix before the backend, so this
  router registers at the bare path like /auth, /home, /tenant.

When SettleOn creates a tenant it calls here to create/map the mirror CMS tenant
up front, so the first university user doesn't have to trigger lazy provisioning
(api/deps._resolve_tenant_by_key) on their first visit. Idempotent: re-running
for an already-mapped tenant is a no-op success.

This endpoint is SYSTEM-LEVEL and PRE-USER. It authenticates ONLY with a
short-lived SettleOn service JWT (typ=="ieqas-service", verified by
verify_ieqas_service_token). It deliberately does NOT use get_current_user /
get_current_tenant_id — there is no user or tenant scope yet; that's the point.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.ieqas_auth import IeqasTokenError, verify_ieqas_service_token
from database import get_db
from models.foundation import Tenant

router = APIRouter(prefix="/ieqas", tags=["ieqas-provision"])


def require_service_token(authorization: str | None = Header(default=None)) -> dict:
    """Extract and verify the SettleOn service token from `Authorization: Bearer`.

    Any failure -> 401. No user/tenant resolution happens here.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    token = authorization[len("bearer ") :].strip()
    try:
        return verify_ieqas_service_token(token)
    except IeqasTokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc))


class ProvisionTenantIn(BaseModel):
    slug: str
    name: str
    display_name: str | None = None


class ProvisionTenantOut(BaseModel):
    ok: bool
    tenant_id: str
    created: bool


@router.post("/provision-tenant", response_model=ProvisionTenantOut)
async def provision_tenant(
    body: ProvisionTenantIn,
    session: AsyncSession = Depends(get_db),
    _claims: dict = Depends(require_service_token),
) -> ProvisionTenantOut:
    slug = body.slug.strip()
    if not slug:
        raise HTTPException(status_code=422, detail="slug is required")

    # 1) Already mapped by settleon_key -> update name, done (idempotent no-op-ish).
    tenant = (
        await session.execute(
            select(Tenant).where(Tenant.settleon_key == slug)
        )
    ).scalar_one_or_none()
    if tenant is not None:
        if body.name:
            tenant.name = body.name
        await session.flush()
        return ProvisionTenantOut(ok=True, tenant_id=str(tenant.id), created=False)

    # 2) An unmapped tenant already exists on this slug (e.g. "chosun" created
    #    before the SettleOn merge) -> claim it by setting settleon_key. Do NOT
    #    insert a duplicate; the settleon_key UNIQUE index would reject it anyway.
    tenant = (
        await session.execute(select(Tenant).where(Tenant.slug == slug))
    ).scalar_one_or_none()
    if tenant is not None:
        if not tenant.settleon_key:
            tenant.settleon_key = slug
            if body.name:
                tenant.name = body.name
            await session.flush()
            return ProvisionTenantOut(ok=True, tenant_id=str(tenant.id), created=False)
        # Slug is taken by a tenant already mapped to a DIFFERENT settleon_key
        # (case 1 would have matched if it were the same). Refuse rather than let
        # the slug UNIQUE index turn a fresh INSERT into a raw 500.
        raise HTTPException(
            status_code=409,
            detail=f"slug '{slug}' is already mapped to a different tenant",
        )

    # 3) Fresh school -> INSERT a minimal baseline tenant. Placeholder values
    #    satisfy the CHECK constraints; the operator fills the real 대학 기준 설정
    #    baseline later via settings. Mirrors api/deps._resolve_tenant_by_key.
    tenant = Tenant(
        slug=slug,
        settleon_key=slug,
        name=body.name or slug,
        school_type="4YEAR",
        certification_status="NOT_CERTIFIED",
        region="NON_METRO",
        enrollment_count=0,
    )
    session.add(tenant)
    await session.flush()  # assign PK; get_db commits on a clean return
    return ProvisionTenantOut(ok=True, tenant_id=str(tenant.id), created=True)
