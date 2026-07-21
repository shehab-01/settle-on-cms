"""Request dependencies — the auth layering.

  get_current_user      -> the signed-in User (any status); 401 if no/invalid cookie.
  require_active         -> same user, 403 unless status == 'active'.
  get_current_tenant_id  -> the active user's tenant_id; 403 if NULL (operators
                            have no tenant scope — they belong in /admin).

TRANSITION DESIGN (Phase 1):
  get_current_user tries the IEQAS external-token cookie FIRST. If present and
  valid, it resolves/creates the tenant and JIT-upserts a local User, then
  returns it. If the IEQAS cookie is absent, it falls back to the existing
  Google/access-cookie path unchanged. Both paths return a real User with the
  same attributes, so require_active / get_current_tenant_id and all ~18
  tenant-scoped routers are untouched.

  Phase 2 removes the access-cookie fallback (and deletes api/security.py); the
  IEQAS path stays.
"""

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import config
from api.ieqas_auth import IeqasTokenError, map_role, verify_ieqas_token
from database import get_db
from models.foundation import Tenant, User


async def _resolve_tenant_by_key(session: AsyncSession, tenant_key: str) -> Tenant:
    """Resolve the SettleOn tenant key (slug) to a local Tenant row.

    Lazy provision: if no tenant carries this settleon_key yet, create a minimal
    one so the first visitor from a newly-onboarded school doesn't hit an empty
    module. The row is intentionally minimal — the real 대학 기준 설정 baseline is
    filled in later via the operator console / settings.
    """
    tenant = (
        await session.execute(
            select(Tenant).where(Tenant.settleon_key == tenant_key)
        )
    ).scalar_one_or_none()
    if tenant is not None:
        return tenant

    # Lazy-provision a minimal tenant. slug must be unique; settleon_key is the
    # stable mapping key. Defaults satisfy the CHECK constraints; adjust later.
    tenant = Tenant(
        slug=tenant_key,
        settleon_key=tenant_key,
        name=tenant_key,
        school_type="4YEAR",
        certification_status="NOT_CERTIFIED",
        region="NON_METRO",
        enrollment_count=0,
    )
    session.add(tenant)
    await session.flush()  # assign PK without committing the whole request yet
    return tenant


async def _user_from_ieqas(session: AsyncSession, claims: dict) -> User:
    """JIT-upsert a local User from verified IEQAS claims and return it.

    Identity key is the SettleOn user id (claims['sub']), stored in google_sub
    (that column is otherwise unused on this path — email is the invite key for
    the retiring Google flow, but for IEQAS the SettleOn sub is the stable id).
    Email is the users table's UNIQUE key, so we also match on it defensively.

    NOTE: SettleOn ids are small integers (1, 2, 3, ...) that can collide with
    leftover un-prefixed google_sub values from the retired Google-auth era. We
    namespace the stored key as f"settleon:{sub}" to keep the two identity spaces
    disjoint. Existing rows still carry a bare google_sub; the email fallback
    below finds and rewrites them with the prefix on next entry (no duplicate row).
    """
    settleon_sub = f"settleon:{claims['sub']}"
    email = claims["email"]
    name = claims.get("name")
    cms_role = map_role(claims["role"])  # raises IeqasTokenError if not permitted

    tenant = await _resolve_tenant_by_key(session, claims["tkey"])

    # Find an existing local user: prefer the SettleOn-sub binding, fall back to
    # email (handles a pre-existing row created under the old Google flow).
    user = (
        await session.execute(
            select(User).where(User.google_sub == settleon_sub)
        )
    ).scalar_one_or_none()
    if user is None:
        user = (
            await session.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if user is None:
        # Create.
        user = User(
            email=email,
            name=name,
            role=cms_role,
            status="active",           # IEQAS arrivals are pre-authenticated by SettleOn
            tenant_id=tenant.id,
            google_sub=settleon_sub,
            last_login_at=now,
        )
        session.add(user)
    else:
        # Update: keep the local row in sync with SettleOn's current identity.
        # (For a legacy row matched by email, this rewrites the bare google_sub
        # into the namespaced form — the row is updated in place, not duplicated.)
        user.email = email
        if name:
            user.name = name
        user.role = cms_role
        user.status = "active"
        user.tenant_id = tenant.id
        user.google_sub = settleon_sub
        user.last_login_at = now

    await session.flush()
    return user


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> User:
    """Resolve the signed-in user.

    IEQAS path (preferred): if the IEQAS cookie is present, verify it, resolve
    the tenant, JIT-upsert the local user, return it.

    Legacy path (fallback, removed in Phase 2): the CMS's own Google access
    cookie. Unchanged from the original implementation.
    """
    # --- IEQAS external-token path -----------------------------------------
    ieqas_cookie = request.cookies.get(config.IEQAS_COOKIE_NAME)
    if ieqas_cookie:
        try:
            claims = verify_ieqas_token(ieqas_cookie)
            return await _user_from_ieqas(session, claims)
        except IeqasTokenError as exc:
            # An IEQAS cookie was presented but is invalid/expired/forbidden.
            # Fail explicitly rather than silently falling back — a present-but-bad
            # IEQAS cookie is an error, not an absence.
            raise HTTPException(status_code=401, detail=str(exc))

    # No IEQAS cookie present -> not authenticated.
    raise HTTPException(status_code=401, detail="not authenticated")


async def require_active(user: User = Depends(get_current_user)) -> User:
    if user.status != "active":
        raise HTTPException(status_code=403, detail="account is not active")
    return user


async def get_current_tenant_id(user: User = Depends(require_active)):
    if user.tenant_id is None:
        raise HTTPException(
            status_code=403,
            detail="operator accounts have no tenant scope; use the operator console (/admin)",
        )
    return user.tenant_id
