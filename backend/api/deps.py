"""Request dependencies — the auth layering.

  get_current_user       -> the signed-in, ACTIVE User from the session cookie;
                            401 (and the cookie is cleared) if missing/invalid.
  require_active         -> same user (kept as the name routers depend on).
  get_current_tenant_id  -> that user's tenant_id; 403 if NULL (operators have
                            no tenant scope — they belong in /admin). Also makes the
                            request work on the 평가연도 chosen on the screen, sent as
                            the X-Eval-Year header (none: the school's current year),
                            and refuses a change of a closed year (WO-U7).

The session is a signed JWT in the host-only `cms_session` cookie (api/security.py).
It is re-checked against the database on every request, so deactivating a user
or changing their password takes effect immediately.
"""

from __future__ import annotations

import time
import uuid

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

import config
from api.security import (
    SESSION_TTL_SECONDS,
    clear_session_cookie_header,
    decode_session_token,
    set_session_cookie,
)
from api.services import years
from database import get_db
from models.foundation import Tenant, User


def _unauthorized(detail: str) -> HTTPException:
    # Also delete the cookie, so the frontend middleware stops treating a dead
    # session as "logged in".
    return HTTPException(
        status_code=401,
        detail=detail,
        headers={"set-cookie": clear_session_cookie_header()},
    )


async def get_current_user(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db),
) -> User:
    token = request.cookies.get(config.SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="not authenticated")

    claims = decode_session_token(token)
    if claims is None:
        raise _unauthorized("session expired")
    try:
        user_id = uuid.UUID(claims["sub"])
    except (ValueError, TypeError):
        raise _unauthorized("invalid session")

    user = await session.get(User, user_id)
    if user is None or user.status != "active" or not user.password_hash:
        raise _unauthorized("account is not active")
    if user.password_changed_at is not None and claims["iat"] < int(
        user.password_changed_at.timestamp()
    ):
        raise _unauthorized("session revoked")

    # Sliding session: past half-life, hand out a fresh cookie. (Only lands on
    # routes that return data, not on ones returning their own Response — fine.)
    if claims["exp"] - time.time() < SESSION_TTL_SECONDS / 2:
        set_session_cookie(response, user.id)

    return user


async def require_active(user: User = Depends(get_current_user)) -> User:
    if user.status != "active":
        raise HTTPException(status_code=403, detail="account is not active")
    return user


YEAR_HEADER = "X-Eval-Year"

# Changes that are not of a 평가연도, so a closed one does not stop them: everything else is refused (409). A route that
# checks the year itself is marked "itself".
NOT_OF_A_YEAR = (
    "/visa/", "/operations/", "/evidence/", "/history/", "/home/", "/users",  # 비자, 상담·민원, 관리대장, 일정, 사용자
    "/students/{sno}/visa",
    "/ieqas/template-check",
    "/ieqas/reports",  # a report changes nothing, and the final one is made after the 마감 (WO-29)
    "/ieqas/submission",  # the files are got ready after the 마감 too (WO-31)
    "/ieqas/form-check",  # itself: 대학 검토 값 저장
    "/indicators/history/import",  # itself: the years are in the file
    "/tenant/config",  # itself: the current 평가연도 can still be changed
    "/tenant/years",  # 연도 시작, 마감, 해제, 승격 and 초안 삭제 name their year
)
ALONE = "/tenant/years"  # these wait until no other request of the school is writing
WRITES = {"POST", "PUT", "PATCH", "DELETE"}


def of_a_year(path: str, params: dict) -> bool:
    """A write to the route ``path`` (as declared, e.g. "/ieqas/claims/{indicator}") changes the 평가연도 it works on."""
    if path.startswith("/uploads/{template}/") and params.get("template") == "visa":
        return False
    return not path.startswith(NOT_OF_A_YEAR)


async def _use_chosen_year(request: Request, session: AsyncSession, tenant_id) -> None:
    raw, write = request.headers.get(YEAR_HEADER), request.method in WRITES
    if raw is not None and not (raw.isascii() and raw.isdigit() and len(raw) == 4):
        raise HTTPException(status_code=422, detail=f"{YEAR_HEADER} must be a year")
    path = request.scope["route"].path
    if write:  # before anything is read, so nothing read is older than a 마감 that has just finished
        await years.hold(session, tenant_id, alone=path.startswith(ALONE))
    try:
        if raw is None:
            await years.leave(session, tenant_id)  # a no-op: only the tests use one session for several requests
        else:
            await years.choose(session, tenant_id, int(raw))
        if write and of_a_year(path, request.path_params):
            await years.ensure_open(session, tenant_id, (await session.get(Tenant, tenant_id)).eval_year)
    except years.YearError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


async def get_current_tenant_id(
    request: Request,
    user: User = Depends(require_active),
    session: AsyncSession = Depends(get_db),
):
    if user.tenant_id is None:
        raise HTTPException(
            status_code=403,
            detail="operator accounts have no tenant scope; use the operator console (/admin)",
        )
    await _use_chosen_year(request, session, user.tenant_id)
    return user.tenant_id


async def require_tenant_admin(
    request: Request,
    user: User = Depends(require_active),
    session: AsyncSession = Depends(get_db),
) -> User:
    """A university admin (대학 관리자) acting within their own tenant."""
    if user.role != "admin" or user.tenant_id is None:
        raise HTTPException(status_code=403, detail="관리자 권한이 필요합니다.")
    await _use_chosen_year(request, session, user.tenant_id)
    return user
