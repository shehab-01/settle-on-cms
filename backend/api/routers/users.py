"""User management — 사용자 관리 (tenant-scoped).

A university admin manages their OWN office's accounts here. The list is scoped
to the current tenant, so the SaaS-operator account (super_admin, tenant_id NULL)
never shows up — that tier lives in the operator console (/admin, see operator.py).

GET   /users              — the tenant's users (ManagedUser[]).
GET   /users/{id}         — one user + activity log (UserDetail).
PATCH /users/{id}/verify  — approve/reject a pending signup.
PATCH /users/{id}/role    — change a user's role.
PATCH /users/{id}/status  — activate / deactivate.

Phase 1-A has no auth, so there's no signed-in actor yet: 활동 로그 is derived
from audit_logs by actor_user_id (empty until actions carry an actor), and
로그인 이력 is empty (login isn't tracked). No `phone` column → "-".
"""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from database import get_db
from models.foundation import AuditLog, User

router = APIRouter(prefix="/users", tags=["users"])

VALID_ROLES = {"super_admin", "admin", "international_office_member"}
VALID_STATUSES = {"pending", "active", "inactive"}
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
    return d.strftime("%Y.%m.%d %H:%M") if d else "-"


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


class UserCreate(BaseModel):
    email: str
    name: str | None = None
    role: str = "international_office_member"
    status: str = "active"


@router.post("", response_model=ManagedUser, status_code=201)
async def create_user(
    body: UserCreate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> ManagedUser:
    """Invite a user into THIS tenant (invite-only signup entry point). The email
    is pre-created; it binds to a Google account on first login. A tenant cannot
    mint a super_admin (operator) — that role is platform-level."""
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=422, detail="email must be valid")
    if body.role not in VALID_ROLES or body.role == "super_admin":
        raise HTTPException(
            status_code=422,
            detail="role must be 'admin' or 'international_office_member'",
        )
    if body.status not in VALID_STATUSES:
        raise HTTPException(status_code=422, detail="invalid status")

    taken = await session.scalar(select(User.id).where(User.email == email))
    if taken is not None:
        raise HTTPException(status_code=409, detail=f"email '{email}' already in use")

    u = User(
        tenant_id=tenant_id,
        email=email,
        name=body.name or email.split("@")[0],
        role=body.role,
        status=body.status,
    )
    session.add(u)
    await session.flush()
    return managed_row(u)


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


class VerifyBody(BaseModel):
    approve: bool


class RoleBody(BaseModel):
    role: str


class StatusBody(BaseModel):
    status: str


@router.patch("/{user_id}/verify")
async def verify_user(
    user_id: str,
    body: VerifyBody,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    u = await _tenant_user(session, tenant_id, user_id)
    u.status = "active" if body.approve else "inactive"
    await session.flush()
    return {"id": str(u.id), "status": u.status}


@router.patch("/{user_id}/role")
async def set_user_role(
    user_id: str,
    body: RoleBody,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    if body.role not in VALID_ROLES:
        raise HTTPException(
            status_code=422,
            detail=f"invalid role (allowed: {', '.join(sorted(VALID_ROLES))})",
        )
    u = await _tenant_user(session, tenant_id, user_id)
    u.role = body.role
    await session.flush()
    return {"id": str(u.id), "role": u.role}


@router.patch("/{user_id}/status")
async def set_user_status(
    user_id: str,
    body: StatusBody,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    if body.status not in VALID_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"invalid status (allowed: {', '.join(sorted(VALID_STATUSES))})",
        )
    u = await _tenant_user(session, tenant_id, user_id)
    u.status = body.status
    await session.flush()
    return {"id": str(u.id), "status": u.status}
