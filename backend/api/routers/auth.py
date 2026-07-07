"""Google OAuth (backend-driven, Authorization Code flow) + session endpoints.

  GET  /auth/google/login     → 302 to Google consent (signed state).
  GET  /auth/google/callback  → exchange code, match user by email, issue cookies,
                                redirect into the frontend by role/status.
  GET  /auth/me               → the signed-in user (any status) for hydration.
  POST /auth/refresh          → rotate access+refresh (reuse ⇒ revoke all).
  POST /auth/logout           → revoke the current refresh jti + clear cookies.

Invite-only: an email with no user row is rejected (/login?error=not_invited).
The Google id_token arrives over a server-to-server TLS exchange, so we decode it
directly (no JWKS) and validate aud / iss / email_verified.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

import config
from api.deps import get_current_user
from api.security import (
    clear_auth_cookies,
    decode_token,
    encode_access,
    encode_refresh,
    encode_state,
    set_auth_cookies,
)
from database import get_db
from models.foundation import RefreshToken, Tenant, User

router = APIRouter(prefix="/auth", tags=["auth"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _frontend(path: str) -> str:
    return f"{config.FRONTEND_URL}{path}"


def _login_error(code: str) -> RedirectResponse:
    return RedirectResponse(_frontend(f"/login?error={code}"), status_code=302)


async def _issue_session(session: AsyncSession, user: User) -> tuple[str, str]:
    """Create a refresh_tokens row and return (access, refresh) JWTs."""
    jti = uuid.uuid4()
    session.add(
        RefreshToken(
            user_id=user.id,
            jti=jti,
            expires_at=_now() + timedelta(days=config.REFRESH_TTL_DAYS),
        )
    )
    await session.flush()
    access = encode_access(
        user_id=str(user.id),
        role=user.role,
        tenant_id=str(user.tenant_id) if user.tenant_id else None,
    )
    refresh = encode_refresh(user_id=str(user.id), jti=str(jti))
    return access, refresh


# --- OAuth ------------------------------------------------------------------
@router.get("/google/login")
async def google_login():
    if not config.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=500, detail="GOOGLE_CLIENT_ID not configured")
    state = encode_state(nonce=secrets.token_urlsafe(16))
    params = {
        "client_id": config.GOOGLE_CLIENT_ID,
        "redirect_uri": config.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": config.GOOGLE_SCOPES,
        "state": state,
        "access_type": "offline",
        "prompt": "select_account",
    }
    return RedirectResponse(f"{config.GOOGLE_AUTH_URL}?{urlencode(params)}", status_code=302)


@router.get("/google/callback")
async def google_callback(
    request: Request,
    session: AsyncSession = Depends(get_db),
):
    code = request.query_params.get("code")
    state = request.query_params.get("state", "")
    if request.query_params.get("error"):
        return _login_error(request.query_params["error"])
    if not code:
        return _login_error("no_code")
    try:
        st = decode_token(state)
        if st.get("typ") != "state":
            raise jwt.InvalidTokenError
    except jwt.PyJWTError:
        return _login_error("invalid_state")

    # Exchange the code for tokens (server-to-server).
    async with httpx.AsyncClient(timeout=10) as client:
        token_res = await client.post(
            config.GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": config.GOOGLE_CLIENT_ID,
                "client_secret": config.GOOGLE_CLIENT_SECRET,
                "redirect_uri": config.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
    if token_res.status_code != 200:
        return _login_error("token_exchange_failed")
    id_token = token_res.json().get("id_token")
    if not id_token:
        return _login_error("no_id_token")

    # Trusted channel → decode without signature verification, validate claims.
    claims = jwt.decode(id_token, options={"verify_signature": False})
    if claims.get("aud") != config.GOOGLE_CLIENT_ID:
        return _login_error("bad_audience")
    if claims.get("iss") not in config.GOOGLE_ISSUERS:
        return _login_error("bad_issuer")
    if not claims.get("email_verified"):
        return _login_error("email_unverified")

    email = claims.get("email")
    user = await session.scalar(select(User).where(User.email == email))
    if user is None:
        return _login_error("not_invited")  # invite-only
    if user.status == "inactive":
        return _login_error("inactive")

    if not user.google_sub:
        user.google_sub = claims.get("sub")
    user.last_login_at = _now()

    access, refresh = await _issue_session(session, user)

    if user.status == "pending":
        dest = "/pending"
    elif user.role == "super_admin":
        dest = "/admin"
    else:
        dest = "/dashboard"
    resp = RedirectResponse(_frontend(dest), status_code=302)
    set_auth_cookies(resp, access=access, refresh=refresh)
    return resp


# --- Session ----------------------------------------------------------------
@router.get("/me")
async def me(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    tenant_name = None
    if user.tenant_id:
        tenant_name = await session.scalar(
            select(Tenant.name).where(Tenant.id == user.tenant_id)
        )
    return {
        "id": str(user.id),
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "status": user.status,
        "tenant_id": str(user.tenant_id) if user.tenant_id else None,
        "tenant_name": tenant_name,
    }


@router.post("/refresh")
async def refresh(request: Request, session: AsyncSession = Depends(get_db)):
    token = request.cookies.get(config.REFRESH_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="no refresh token")
    try:
        payload = decode_token(token)
        if payload.get("typ") != "refresh":
            raise jwt.InvalidTokenError
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="invalid refresh token")

    try:
        jti = uuid.UUID(payload["jti"])
    except (KeyError, ValueError):
        raise HTTPException(status_code=401, detail="invalid refresh token")

    rt = await session.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
    if rt is None:
        raise HTTPException(status_code=401, detail="unknown refresh token")
    if rt.revoked_at is not None:
        # Reuse of a rotated token ⇒ treat as theft: revoke every live token.
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == rt.user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=_now())
        )
        raise HTTPException(status_code=401, detail="refresh token reuse detected")
    if rt.expires_at <= _now():
        raise HTTPException(status_code=401, detail="refresh token expired")

    user = await session.get(User, rt.user_id)
    if user is None or user.status != "active":
        raise HTTPException(status_code=401, detail="account not active")

    rt.revoked_at = _now()  # rotate
    access, new_refresh = await _issue_session(session, user)
    resp = JSONResponse({"ok": True})
    set_auth_cookies(resp, access=access, refresh=new_refresh)
    return resp


@router.post("/logout")
async def logout(request: Request, session: AsyncSession = Depends(get_db)):
    token = request.cookies.get(config.REFRESH_COOKIE_NAME)
    if token:
        try:
            payload = decode_token(token)
            jti = uuid.UUID(payload.get("jti", ""))
            await session.execute(
                update(RefreshToken)
                .where(RefreshToken.jti == jti, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=_now())
            )
        except (jwt.PyJWTError, ValueError):
            pass
    resp = JSONResponse({"ok": True})
    clear_auth_cookies(resp)
    return resp
