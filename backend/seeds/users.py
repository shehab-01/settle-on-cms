"""Seed platform + tenant users.

Models the 3-tier multi-tenant hierarchy:
  - SaaS operator (us)      → super_admin, tenant_id NULL  (managed in /admin)
  - University admin        → admin,       tenant = gangseo
  - Int'l office staff      → international_office_member, tenant = gangseo

Names/emails line up with the 담당자 already used in the sample uploads so the
roster and the account list tell one coherent story. Idempotent: upsert on email.

Seeded accounts have NO password. To sign in as one locally, set a password:
  docker compose ... exec backend python scripts/set_password.py kim@gangseo.ac.kr

  docker compose ... exec backend python seeds/users.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models.foundation import Tenant, User

DEMO_TENANT_SLUG = "gangseo"

# SaaS operator — no tenant (cross-tenant platform account).
OPERATOR = dict(
    email="ops@settleon.io",
    name="SettleOn 운영자",
    role="super_admin",
    status="active",
    last_login_at=datetime(2026, 6, 25, 9, 12, tzinfo=timezone.utc),
)

# Tenant users (email, name, role, status, last_login_at)
TENANT_USERS = [
    ("kim@gangseo.ac.kr", "김국제", "admin", "active", datetime(2026, 6, 25, 8, 40, tzinfo=timezone.utc)),
    ("lee@gangseo.ac.kr", "이담당", "international_office_member", "active", datetime(2026, 6, 24, 17, 40, tzinfo=timezone.utc)),
    ("park@gangseo.ac.kr", "박담당", "international_office_member", "active", datetime(2026, 6, 25, 8, 55, tzinfo=timezone.utc)),
    ("choi@gangseo.ac.kr", "최담당", "international_office_member", "active", datetime(2026, 6, 20, 14, 2, tzinfo=timezone.utc)),
    ("jung@gangseo.ac.kr", "정신입", "international_office_member", "invited", None),
    ("oh@gangseo.ac.kr", "오비활", "international_office_member", "inactive", datetime(2026, 2, 11, 10, 20, tzinfo=timezone.utc)),
]


def _async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit("DATABASE_URL not set (run inside the backend container).")
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


async def _upsert(session, *, tenant_id, email, name, role, status, last_login_at):
    stmt = pg_insert(User).values(
        tenant_id=tenant_id,
        email=email,
        name=name,
        role=role,
        status=status,
        last_login_at=last_login_at,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[User.email],
        set_={
            "tenant_id": stmt.excluded.tenant_id,
            "name": stmt.excluded.name,
            "role": stmt.excluded.role,
            "status": stmt.excluded.status,
            "last_login_at": stmt.excluded.last_login_at,
        },
    )
    await session.execute(stmt)


async def seed(session) -> tuple[int, int]:
    tenant_id = await session.scalar(
        select(Tenant.id).where(Tenant.slug == DEMO_TENANT_SLUG)
    )
    if tenant_id is None:
        raise SystemExit(
            f"Demo tenant '{DEMO_TENANT_SLUG}' not seeded — run seeds/demo_gangseo.py first."
        )

    await _upsert(session, tenant_id=None, **OPERATOR)
    for email, name, role, status, last_login in TENANT_USERS:
        await _upsert(
            session,
            tenant_id=tenant_id,
            email=email,
            name=name,
            role=role,
            status=status,
            last_login_at=last_login,
        )
    return 1, len(TENANT_USERS)


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            operators, tenant_users = await seed(session)
            await session.commit()
        print(
            f"Seeded users: {operators} SaaS operator + {tenant_users} tenant users "
            f"for '{DEMO_TENANT_SLUG}'."
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
