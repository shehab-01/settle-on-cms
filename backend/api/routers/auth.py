"""Authentication — email + password, invite / reset links.

  POST /auth/login                 {email, password}  -> sets cms_session, returns me
  POST /auth/logout                                   -> clears cms_session
  GET  /auth/me                                       -> the signed-in user
  POST /auth/password/forgot       {email}            -> always 200; emails a reset link
  GET  /auth/password/token?token=                    -> what the link is for (invite/reset)
  POST /auth/password/set          {token, password, name?} -> sets password, signs in
  POST /auth/password/change       {current_password, new_password}

Accounts are invite-only (routers/users.py, routers/operator.py create them).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

import config
from api.deps import get_current_user, require_active
from api.security import (
    clear_session_cookie,
    hash_password,
    password_needs_rehash,
    password_problem,
    set_session_cookie,
    verify_password,
)
from api.services.account_links import (
    INVITE,
    RESET,
    find_valid_link,
    issue_link_token,
    recent_reset_exists,
    send_reset_email,
    tenant_name_for,
)
from database import get_db
from models.foundation import AuthToken, Tenant, User

router = APIRouter(prefix="/auth", tags=["auth"])

BAD_CREDENTIALS = "이메일 또는 비밀번호가 올바르지 않습니다."
BAD_LINK = "링크가 유효하지 않거나 만료되었습니다. 관리자에게 초대 재발송을 요청하거나 비밀번호 찾기를 다시 진행해 주세요."


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _norm_email(email: str) -> str:
    return email.strip().lower()


async def _user_by_email(session: AsyncSession, email: str) -> User | None:
    return await session.scalar(select(User).where(func.lower(User.email) == email))


async def _me(session: AsyncSession, user: User) -> dict:
    tenant_name = None
    tenant_slug = None
    if user.tenant_id:
        row = (
            await session.execute(
                select(Tenant.name, Tenant.slug).where(Tenant.id == user.tenant_id)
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
        # URL slug (e.g. "gangseo") — display/UX only; the session's user.tenant_id
        # is what scopes data on the backend.
        "tenant_slug": tenant_slug,
    }


# --- login / logout / me -----------------------------------------------------
class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/login")
async def login(
    body: LoginIn,
    response: Response,
    session: AsyncSession = Depends(get_db),
):
    now = _utcnow()
    user = await _user_by_email(session, _norm_email(body.email))

    if user is not None and user.locked_until is not None and user.locked_until > now:
        raise HTTPException(
            status_code=429,
            detail="로그인 시도가 너무 많습니다. 잠시 후 다시 시도해 주세요.",
        )

    ok = await run_in_threadpool(
        verify_password, user.password_hash if user else None, body.password
    )
    if not ok or user is None:
        if user is not None and user.password_hash:
            user.failed_login_count += 1
            if user.failed_login_count >= config.LOGIN_MAX_FAILURES:
                user.failed_login_count = 0
                user.locked_until = now + timedelta(minutes=config.LOGIN_LOCKOUT_MINUTES)
            await session.commit()  # get_db rolls back on the raise below
        raise HTTPException(status_code=401, detail=BAD_CREDENTIALS)

    # Correct password from here on — safe to say why access is refused.
    if user.status != "active":
        raise HTTPException(
            status_code=403,
            detail="비활성화된 계정입니다. 소속 대학 관리자에게 문의하세요.",
        )

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    if password_needs_rehash(user.password_hash):
        user.password_hash = await run_in_threadpool(hash_password, body.password)
    await session.flush()

    set_session_cookie(response, user.id)
    return await _me(session, user)


@router.post("/logout")
async def logout(response: Response):
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/me")
async def me(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    return await _me(session, user)


# --- forgot / set password ---------------------------------------------------
class ForgotIn(BaseModel):
    email: str


@router.post("/password/forgot")
async def forgot_password(
    body: ForgotIn,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
):
    """Always answers the same way, whether or not the email has an account."""
    user = await _user_by_email(session, _norm_email(body.email))
    if (
        user is not None
        and user.status in ("active", "invited")
        and not await recent_reset_exists(session, user)
    ):
        raw = await issue_link_token(session, user, RESET)
        await session.commit()  # the link must work before the email is sent
        background.add_task(send_reset_email, user.email, user.name, raw)
    return {"ok": True}


@router.get("/password/token")
async def link_info(token: str, session: AsyncSession = Depends(get_db)):
    found = await find_valid_link(session, token)
    if found is None:
        raise HTTPException(status_code=400, detail=BAD_LINK)
    tok, user = found
    return {
        "purpose": tok.purpose,
        "email": user.email,
        "name": user.name,
        "tenant_name": await tenant_name_for(session, user),
    }


class SetPasswordIn(BaseModel):
    token: str
    password: str
    name: str | None = None


@router.post("/password/set")
async def set_password(
    body: SetPasswordIn,
    response: Response,
    session: AsyncSession = Depends(get_db),
):
    """Complete an invite or a reset: set the password, activate, sign in."""
    found = await find_valid_link(session, body.token)
    if found is None:
        raise HTTPException(status_code=400, detail=BAD_LINK)
    tok, user = found

    problem = password_problem(body.password)
    if problem:
        raise HTTPException(status_code=422, detail=problem)

    if tok.purpose == INVITE and body.name and body.name.strip():
        user.name = body.name.strip()[:100]
    user.password_hash = await run_in_threadpool(hash_password, body.password)
    user.password_changed_at = _utcnow()  # signs out any other session
    user.status = "active"
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = _utcnow()
    # Every outstanding link for this user is spent now.
    await session.execute(delete(AuthToken).where(AuthToken.user_id == user.id))
    await session.flush()

    set_session_cookie(response, user.id)
    return await _me(session, user)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


@router.post("/password/change")
async def change_password(
    body: ChangePasswordIn,
    response: Response,
    user: User = Depends(require_active),
    session: AsyncSession = Depends(get_db),
):
    ok = await run_in_threadpool(verify_password, user.password_hash, body.current_password)
    if not ok:
        raise HTTPException(status_code=400, detail="현재 비밀번호가 올바르지 않습니다.")
    problem = password_problem(body.new_password)
    if problem:
        raise HTTPException(status_code=422, detail=problem)

    user.password_hash = await run_in_threadpool(hash_password, body.new_password)
    user.password_changed_at = _utcnow()  # other devices are signed out
    await session.flush()
    set_session_cookie(response, user.id)  # ...but this one stays signed in
    return {"ok": True}
