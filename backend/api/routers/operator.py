"""SaaS-operator console — cross-tenant administration (/admin/tenants).

This is OUR console (the platform operator), not a university's. It is NOT
tenant-scoped: it lists/creates tenants and inspects any tenant's users.

`require_operator` is the real gate — the signed-in user must be an active
super_admin (tenant_id NULL). Every route here depends on it.

GET  /admin/tenants                         — every university + user/student counts.
POST /admin/tenants                         — onboard a university + invite its admin.
GET  /admin/tenants/{id}/users              — that university's user accounts.
POST /admin/tenants/{id}/users/{uid}/invite — re-send a user's invite.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import require_active
from api.routers.users import ManagedUser, managed_row, _ROLE_RANK
from api.services.account_links import InviteOutcome, send_invite
from database import get_db
from datetime import datetime
from models.domain import Student
from models.foundation import Tenant, User

router = APIRouter(prefix="/admin/tenants", tags=["operator"])

SCHOOL_TYPES = {"4YEAR", "COLLEGE", "GRAD_SCHOOL"}
CERT_STATUSES = {"CERTIFIED", "NOT_CERTIFIED"}
REGIONS = {"METRO", "NON_METRO"}


async def require_operator(user: User = Depends(require_active)) -> User:
    """SaaS-operator gate: active super_admin with no tenant only."""
    if user.role != "super_admin" or user.tenant_id is not None:
        raise HTTPException(status_code=403, detail="operator access required")
    return user


class TenantSummary(BaseModel):
    id: str
    slug: str
    name: str
    school_type: str
    certification_status: str
    region: str
    enrollment_count: int
    domestic_avg_net_tuition: float | None
    user_count: int
    student_count: int


class TenantCreated(TenantSummary):
    invite: InviteOutcome


class TenantCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=50, pattern=r"^[a-z0-9-]+$")
    name: str = Field(min_length=1, max_length=200)
    admin_email: str = Field(min_length=3, max_length=255)  # becomes the 대학 관리자
    school_type: str = "4YEAR"
    certification_status: str = "CERTIFIED"
    region: str = "METRO"
    enrollment_count: int = Field(default=0, ge=0)
    domestic_avg_net_tuition: float | None = None


def _summary(t: Tenant, users: int, students: int) -> TenantSummary:
    return TenantSummary(
        id=str(t.id),
        slug=t.slug,
        name=t.name,
        school_type=t.school_type,
        certification_status=t.certification_status,
        region=t.region,
        enrollment_count=t.enrollment_count,
        domestic_avg_net_tuition=(
            float(t.domestic_avg_net_tuition)
            if t.domestic_avg_net_tuition is not None
            else None
        ),
        user_count=users,
        student_count=students,
    )


def _validate(field: str, value: str, allowed: set[str]) -> None:
    if value not in allowed:
        raise HTTPException(
            status_code=422,
            detail=f"invalid {field} '{value}' (allowed: {', '.join(sorted(allowed))})",
        )


@router.get("", response_model=list[TenantSummary])
async def list_tenants(
    session: AsyncSession = Depends(get_db),
    _=Depends(require_operator),
) -> list[TenantSummary]:
    tenants = (
        await session.execute(select(Tenant).order_by(Tenant.name))
    ).scalars().all()
    user_counts = dict(
        (await session.execute(
            select(User.tenant_id, func.count()).group_by(User.tenant_id)
        )).all()
    )
    student_counts = dict(
        (await session.execute(
            select(Student.tenant_id, func.count()).group_by(Student.tenant_id)
        )).all()
    )
    return [
        _summary(t, user_counts.get(t.id, 0), student_counts.get(t.id, 0))
        for t in tenants
    ]


@router.post("", response_model=TenantCreated, status_code=201)
async def create_tenant(
    body: TenantCreate,
    session: AsyncSession = Depends(get_db),
    operator: User = Depends(require_operator),
) -> TenantCreated:
    _validate("school_type", body.school_type, SCHOOL_TYPES)
    _validate("certification_status", body.certification_status, CERT_STATUSES)
    _validate("region", body.region, REGIONS)

    admin_email = body.admin_email.strip().lower()
    if "@" not in admin_email:
        raise HTTPException(status_code=422, detail="admin_email must be a valid email")

    exists = await session.scalar(select(Tenant.id).where(Tenant.slug == body.slug))
    if exists is not None:
        raise HTTPException(status_code=409, detail=f"slug '{body.slug}' already exists")
    email_taken = await session.scalar(
        select(User.id).where(func.lower(User.email) == admin_email)
    )
    if email_taken is not None:
        raise HTTPException(status_code=409, detail=f"email '{admin_email}' already in use")

    t = Tenant(
        slug=body.slug,
        name=body.name,
        school_type=body.school_type,
        certification_status=body.certification_status,
        region=body.region,
        enrollment_count=body.enrollment_count,
        domestic_avg_net_tuition=(
            Decimal(str(body.domestic_avg_net_tuition))
            if body.domestic_avg_net_tuition is not None
            else None
        ),
    )
    session.add(t)
    await session.flush()

    # The university admin: created as 'invited' and emailed a set-password link.
    admin = User(
        tenant_id=t.id,
        email=admin_email,
        name=admin_email.split("@")[0],
        role="admin",
        status="invited",
    )
    session.add(admin)
    await session.flush()
    outcome = await send_invite(session, admin, inviter_name=operator.name)
    return TenantCreated(**_summary(t, 1, 0).model_dump(), invite=outcome)


@router.get("/{tenant_id}/users", response_model=list[ManagedUser])
async def tenant_users(
    tenant_id: str,
    session: AsyncSession = Depends(get_db),
    _=Depends(require_operator),
) -> list[ManagedUser]:
    try:
        tid = uuid.UUID(tenant_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="tenant not found")
    if await session.get(Tenant, tid) is None:
        raise HTTPException(status_code=404, detail="tenant not found")

    users = (
        await session.execute(select(User).where(User.tenant_id == tid))
    ).scalars().all()
    users.sort(key=lambda u: (_ROLE_RANK.get(u.role, 9), u.created_at or datetime.min))
    return [managed_row(u) for u in users]


@router.post("/{tenant_id}/users/{user_id}/invite", response_model=InviteOutcome)
async def resend_tenant_invite(
    tenant_id: str,
    user_id: str,
    session: AsyncSession = Depends(get_db),
    operator: User = Depends(require_operator),
) -> InviteOutcome:
    try:
        tid, uid = uuid.UUID(tenant_id), uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="user not found")
    u = await session.scalar(select(User).where(User.tenant_id == tid, User.id == uid))
    if u is None:
        raise HTTPException(status_code=404, detail="user not found")
    if u.password_hash:
        raise HTTPException(status_code=409, detail="이미 비밀번호를 설정한 사용자입니다.")
    if u.status == "inactive":
        raise HTTPException(status_code=409, detail="비활성 사용자입니다.")
    return await send_invite(session, u, inviter_name=operator.name)
