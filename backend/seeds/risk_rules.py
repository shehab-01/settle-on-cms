"""Seed the deterministic risk scoring rules (DB-driven, tunable).

SIGNAL rows = point weights; LEVEL rows = tone cutoffs (score >= value).
  overstay 50 · dropout 40 · visa 30/60/90d 25/15/8 · attendance <70/<80 20/10
  · TOPIK below required 15 · law-ed not completed 10
  HIGH >= 70, MID >= 40  (else low)

Idempotent. Run inside the backend container:
  docker compose ... exec backend python seeds/risk_rules.py
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models.risk import RiskRule

EFFECTIVE_YEAR = 2025

SIGNALS = [
    ("OVERSTAY", 50, "불법체류 확정"),
    ("DROPOUT", 40, "중도탈락 기록"),
    ("VISA_30", 25, "체류만료 30일 이내"),
    ("VISA_60", 15, "체류만료 60일 이내"),
    ("VISA_90", 8, "체류만료 90일 이내"),
    ("ATTENDANCE_70", 20, "출석률 70% 미만"),
    ("ATTENDANCE_80", 10, "출석률 80% 미만"),
    ("TOPIK_GAP", 15, "TOPIK 기준 미충족"),
    ("LAWEDU", 10, "한국법령교육 미이수"),
]
LEVELS = [
    ("HIGH", 70, "high tone cutoff"),
    ("MID", 40, "mid tone cutoff"),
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


async def seed(session) -> int:
    rows = (
        [dict(kind="SIGNAL", code=c, value=v, effective_year=EFFECTIVE_YEAR, note=n) for c, v, n in SIGNALS]
        + [dict(kind="LEVEL", code=c, value=v, effective_year=EFFECTIVE_YEAR, note=n) for c, v, n in LEVELS]
    )
    stmt = pg_insert(RiskRule).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_risk_rules",
        set_={"value": stmt.excluded.value, "note": stmt.excluded.note},
    )
    await session.execute(stmt)
    return len(rows)


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            n = await seed(session)
            await session.commit()
            total = await session.scalar(select(func.count()).select_from(RiskRule))
        print(f"Seeded risk_rules: {total} rows (expected {n}).")
        if total != n:
            raise SystemExit("risk_rules count mismatch")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
