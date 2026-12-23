"""User management — 사용자 관리 (tenant-scoped).

A university admin manages their OWN office's accounts here. The list is scoped
to the current tenant, so the SaaS-operator account (super_admin, tenant_id NULL)
never shows up — that tier lives in the operator console (/admin, see operator.py).

Reads are open to any active member of the tenant; every write requires a
대학 관리자 (role 'admin') of that tenant — see deps.require_tenant_admin.

GET    /users              — the tenant's users (ManagedUser[]).
GET    /users/{id}         — one user + activity log (UserDetail).
POST   /users              — invite a user (emails a set-password link).
POST   /users/{id}/invite  — re-send the invite (user has no password yet).
DELETE /users/{id}         — cancel an invite that was never accepted.
PATCH  /users/{id}/role    — change a user's role (admin | international_office_member).
PATCH  /users/{id}/status  — activate / deactivate.

An admin cannot change their own role or status (no self-lockout), and no tenant
user can grant 'super_admin' — that is the platform operator, created only via
scripts/set_password.py --superadmin.

활동 로그 is derived from audit_logs by actor_user_id; 로그인 이력 is empty (only
last_login_at is tracked). No `phone` column → "-".
"""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_tenant_admin
from api.timefmt import kst_text
from api.services.account_links import InviteOutcome, send_invite
from database import get_db
from models.foundation import AuditLog, User

router = APIRouter(prefix="/users", tags=["users"])

# Roles a tenant admin may grant. 'super_admin' (platform operator) is never one.
ASSIGNABLE_ROLES = {"admin", "international_office_member"}
# Statuses settable by hand; 'invited' is set by the invite flow only.
SETTABLE_STATUSES = {"active", "inactive"}
DEFAULT_OFFICE = "국제처"

# Sort: 대학 관리자 first, then 담당자; operator (super_admin) would sort first but
# is filtered out of the tenant list anyway.
_ROLE_RANK = {"super_admin": 0, "admin": 1, "international_office_member": 2}


class ManagedUser(BaseModel):
    id: str
    name: str
    email: str
    role: str
    status: str
    office: str
    initial: str
    createdAt: str
    lastLogin: str
    # False until the person accepts their invite (or completes a reset).
    passwordSet: bool


class InvitedUser(ManagedUser):
    invite: InviteOutcome


class UserActivity(BaseModel):
    id: str
    datetime: str
    action: str


class LoginRecord(BaseModel):
    datetime: str
    ip: str
    device: str


class UserDetail(ManagedUser):
    phone: str
    activities: list[UserActivity]
    loginHistory: list[LoginRecord]


def _fmt_dt(d: datetime | None) -> str:
    return kst_text(d)  # WO-U3: Korean time


def _fmt_day(d: datetime | None) -> str:
    return d.strftime("%Y.%m.%d") if d else "-"


def managed_row(u: User) -> ManagedUser:
    name = u.name or u.email
    return ManagedUser(
        id=str(u.id),
        name=name,
        email=u.email,
        role=u.role,
        status=u.status,
        office=DEFAULT_OFFICE,
        initial=(name[:1] or "?"),
        createdAt=_fmt_day(u.created_at),
        lastLogin=_fmt_dt(u.last_login_at),
        passwordSet=bool(u.password_hash),
    )


async def _tenant_user(session: AsyncSession, tenant_id, user_id: str) -> User:
    try:
        uid = uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="user not found")
    u = await session.scalar(
        select(User).where(User.tenant_id == tenant_id, User.id == uid)
    )
    if u is None:
        raise HTTPException(status_code=404, detail="user not found")
    return u


@router.get("", response_model=list[ManagedUser])
async def list_users(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[ManagedUser]:
    users = (
        await session.execute(select(User).where(User.tenant_id == tenant_id))
    ).scalars().all()
    users.sort(key=lambda u: (_ROLE_RANK.get(u.role, 9), u.created_at or datetime.min))
    return [managed_row(u) for u in users]


class UserInvite(BaseModel):
    email: str
    name: str | None = None
    role: str = "international_office_member"


@router.post("", response_model=InvitedUser, status_code=201)
async def invite_user(
    body: UserInvite,
    session: AsyncSession = Depends(get_db),
    actor: User = Depends(require_tenant_admin),
) -> InvitedUser:
    """Invite a user into THIS tenant: create the account (status 'invited', no
    password) and email a set-password link. If the email can't be sent, the
    response carries the link so the admin can pass it on."""
    email = body.email.strip().lower()
    if "@" not in email or len(email) > 255:
        raise HTTPException(status_code=422, detail="유효한 이메일을 입력하세요.")
    if body.role not in ASSIGNABLE_ROLES:
        raise HTTPException(
            status_code=422,
            detail="role must be 'admin' or 'international_office_member'",
        )

    taken = await session.scalar(select(User.id).where(func.lower(User.email) == email))
    if taken is not None:
        raise HTTPException(status_code=409, detail=f"이미 등록된 이메일입니다: {email}")

    u = User(
        tenant_id=actor.tenant_id,
        email=email,
        name=(body.name or "").strip()[:100] or email.split("@")[0],
        role=body.role,
        status="invited",
    )
    session.add(u)
    await session.flush()
    outcome = await send_invite(session, u, inviter_name=actor.name)
    return InvitedUser(**managed_row(u).model_dump(), invite=outcome)


@router.post("/{user_id}/invite", response_model=InviteOutcome)
async def resend_invite(
    user_id: str,
    session: AsyncSession = Depends(get_db),
    actor: User = Depends(require_tenant_admin),
) -> InviteOutcome:
    """Re-send the invite (a new link; the old one stops working)."""
    u = await _tenant_user(session, actor.tenant_id, user_id)
    if u.password_hash:
        raise HTTPException(
            status_code=409,
            detail="이미 비밀번호를 설정한 사용자입니다. 비밀번호를 잊었다면 로그인 화면의 '비밀번호 찾기'를 이용하세요.",
        )
    if u.status == "inactive":
        raise HTTPException(status_code=409, detail="비활성 사용자입니다. 먼저 활성화하세요.")
    return await send_invite(session, u, inviter_name=actor.name)


@router.delete("/{user_id}", status_code=204)
async def cancel_invite(
    user_id: str,
    session: AsyncSession = Depends(get_db),
    actor: User = Depends(require_tenant_admin),
) -> None:
    """Delete an invited account that never signed in (e.g. a mistyped email)."""
    u = await _tenant_user(session, actor.tenant_id, user_id)
    if u.status != "invited" or u.password_hash or u.last_login_at:
        raise HTTPException(
            status_code=409,
            detail="초대 수락 전인 사용자만 삭제할 수 있습니다. 대신 비활성화하세요.",
        )
    await session.delete(u)
    await session.flush()


@router.get("/{user_id}", response_model=UserDetail)
async def get_user(
    user_id: str,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> UserDetail:
    u = await _tenant_user(session, tenant_id, user_id)

    audits = (
        await session.execute(
            select(AuditLog)
            .where(AuditLog.actor_user_id == u.id)
            .order_by(AuditLog.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    activities = [
        UserActivity(id=str(a.id), datetime=_fmt_dt(a.created_at), action=a.action)
        for a in audits
    ]

    base = managed_row(u).model_dump()
    return UserDetail(**base, phone="-", activities=activities, loginHistory=[])


class RoleBody(BaseModel):
    role: str


class StatusBody(BaseModel):
    status: str


def _not_self(actor: User, u: User) -> None:
    if u.id == actor.id:
        raise HTTPException(
            status_code=409,
            detail="본인 계정의 역할이나 상태는 변경할 수 없습니다. 다른 관리자에게 요청하세요.",
        )


@router.patch("/{user_id}/role")
async def set_user_role(
    user_id: str,
    body: RoleBody,
    session: AsyncSession = Depends(get_db),
    actor: User = Depends(require_tenant_admin),
):
    if body.role not in ASSIGNABLE_ROLES:
        raise HTTPException(
            status_code=422,
            detail=f"invalid role (allowed: {', '.join(sorted(ASSIGNABLE_ROLES))})",
        )
    u = await _tenant_user(session, actor.tenant_id, user_id)
    _not_self(actor, u)
    u.role = body.role
    await session.flush()
    return {"id": str(u.id), "role": u.role}


@router.patch("/{user_id}/status")
async def set_user_status(
    user_id: str,
    body: StatusBody,
    session: AsyncSession = Depends(get_db),
    actor: User = Depends(require_tenant_admin),
):
    if body.status not in SETTABLE_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"invalid status (allowed: {', '.join(sorted(SETTABLE_STATUSES))})",
        )
    u = await _tenant_user(session, actor.tenant_id, user_id)
    _not_self(actor, u)
    status = body.status
    if status == "active" and not u.password_hash:
        # Re-enabling someone who never set a password puts them back to
        # "invited" — they still need an invite link to get in.
        status = "invited"
    u.status = status
    await session.flush()
    return {"id": str(u.id), "status": u.status}
