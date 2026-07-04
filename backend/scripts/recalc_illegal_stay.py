"""Run the illegal-stay recalc for Gangseo and print the stored verdict.

Prereqs (in order):
  1. alembic upgrade head        (creates students + illegal_stay_confirmations)
  2. seeds/illegal_stay.py       (thresholds — slice 02)
  3. seeds/demo_gangseo.py       (tenant + students + confirmations — this slice)

Run inside the backend container:
  docker compose -f docker-compose.yml -f docker-compose.local.yml \
      exec backend python scripts/recalc_illegal_stay.py
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.services.recalc import recalc_illegal_stay
from models.foundation import Tenant

EVAL_YEAR = 2026
TENANT_SLUG = "gangseo"


def _async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit("DATABASE_URL is not set. Run inside the backend container.")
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
            tenant = await session.scalar(
                select(Tenant).where(Tenant.slug == TENANT_SLUG)
            )
            if tenant is None:
                raise SystemExit(
                    f"Tenant '{TENANT_SLUG}' not found. Run seeds/demo_gangseo.py first."
                )

            result = await recalc_illegal_stay(
                session, tenant_id=tenant.id, eval_year=EVAL_YEAR
            )
            await session.commit()

        pct = f"{result.calculated_value}%"
        verdict = "PASS" if result.passed else "FAIL"
        print("=" * 56)
        print(f" Illegal-stay recalc — {tenant.name} ({tenant.slug}), {EVAL_YEAR}")
        print("=" * 56)
        print(f"  numerator (confirmed overstays) : {result.numerator}")
        print(f"  denominator (enrolled, Apr 1)   : {result.denominator}")
        print(f"  calculated rate                 : {pct}")
        print(f"  passed                          : {verdict}")
        print(f"  risk status                     : {result.risk_status}")
        print(f"  threshold row used              : {result.threshold_id}")
        print("=" * 56)
        print("Stored in indicator_results — this is what the screens will read.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
