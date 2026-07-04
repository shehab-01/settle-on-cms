"""Run the tuition recalc for Gangseo and print the stored verdict.

Prereqs: alembic upgrade head; seeds/tuition.py; seeds/demo_gangseo.py;
seeds/demo_tuition.py.
  docker compose ... exec backend python scripts/recalc_tuition.py
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.services.recalc import recalc_tuition
from models.foundation import Tenant

EVAL_YEAR = 2026
TENANT_SLUG = "gangseo"


def _async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit("DATABASE_URL not set (run inside the backend container).")
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            tenant = await session.scalar(select(Tenant).where(Tenant.slug == TENANT_SLUG))
            if tenant is None:
                raise SystemExit("Tenant 'gangseo' not found. Run seeds/demo_gangseo.py first.")
            result = await recalc_tuition(session, tenant_id=tenant.id, eval_year=EVAL_YEAR)
            await session.commit()

        print("=" * 60)
        print(f" Tuition-burden recalc — {tenant.name} ({tenant.slug}), {EVAL_YEAR}")
        print("=" * 60)
        print(f"  region                       : {tenant.region}")
        print(f"  numerator (foreign avg net)  : {result.numerator}")
        print(f"  denominator (domestic avg)   : {result.denominator}")
        print(f"  burden ratio                 : {result.calculated_value}%")
        print(f"  passed (>= 80% metro)        : {'PASS' if result.passed else 'FAIL'}")
        print(f"  threshold row used           : {result.threshold_id}")
        print("=" * 60)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
