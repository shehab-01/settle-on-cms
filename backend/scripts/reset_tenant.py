"""Dev tool — wipe a tenant's UPLOADED + COMPUTED data so you can re-run test files.

Deletes (for the given tenant slug): students (cascades to visa/topik/tuition/law-ed/
dropout/illegal-stay/attendance/counseling rows), indicator_results (incl. imported
history), upload_batches, audit_logs. KEEPS the tenant baseline, users, evidence,
operational logs, and the rulebook.

  docker compose ... exec backend python scripts/reset_tenant.py [slug]
  (slug defaults to 'gangseo')
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models.foundation import AuditLog, Tenant
from models.domain import Student
from models.rule_engine import IndicatorResult
from models.operations import UploadBatch

DEFAULT_SLUG = "gangseo"


def _async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit("DATABASE_URL not set (run inside the backend container).")
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


async def reset(session, slug: str) -> dict:
    tenant_id = await session.scalar(select(Tenant.id).where(Tenant.slug == slug))
    if tenant_id is None:
        raise SystemExit(f"Tenant '{slug}' not found.")

    counts = {}
    for label, model in (
        ("students", Student),           # cascades to all child domain rows
        ("indicator_results", IndicatorResult),
        ("upload_batches", UploadBatch),
        ("audit_logs", AuditLog),
    ):
        res = await session.execute(delete(model).where(model.tenant_id == tenant_id))
        counts[label] = res.rowcount
    return counts


async def main() -> None:
    slug = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SLUG
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            counts = await reset(session, slug)
            await session.commit()
        print(f"Reset tenant '{slug}': {counts}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
