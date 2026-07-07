"""Request dependencies — the auth layering.

  get_current_user      -> the signed-in User (any status); 401 if no/invalid cookie.
  require_active         -> same user, 403 unless status == 'active'.
  get_current_tenant_id  -> the active user's tenant_id; 403 if NULL (operators
                            have no tenant scope — they belong in /admin).
"""

import uuid

import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

import config
from api.security import decode_token
from database import get_db
from models.foundation import User


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> User:
    """Resolve the signed-in user from the access-token cookie. Returns the user
    regardless of status (so /auth/me can report a pending account); status gating
    is done by require_active. Raises 401 if the cookie is missing/invalid/expired.
    """
    token = request.cookies.get(config.ACCESS_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="not authenticated")
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="invalid or expired session")
    if payload.get("typ") != "access":
        raise HTTPException(status_code=401, detail="invalid token type")
    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(status_code=401, detail="invalid token")
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="user not found")
    return user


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
