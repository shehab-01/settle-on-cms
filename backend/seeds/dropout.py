"""Seed the DROPOUT_RATE indicator and its threshold rows (from the CEO doc).

Certified-only (the doc gives no NOT_CERTIFIED failure criteria for dropout).
All RATIO / LT. Vocational = 4-year +1%p at each tier. 4-year and Graduate share
the same numbers; we seed explicit rows per school_type.

  4YEAR / GRAD_SCHOOL:  <100 <8% | 100-500 <7% | 500-1000 <6.5% | >=1000 <6%
  COLLEGE:              <100 <9% | 100-500 <8% | 500-1000 <7.5% | >=1000 <7%

Idempotent. Run inside the backend container:
  docker compose ... exec backend python seeds/dropout.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models.rule_engine import Indicator, IndicatorThreshold

DROPOUT_RATE = "DROPOUT_RATE"
EFFECTIVE_YEAR = 2025

# (school, min, max, value)  — all RATIO / LT
_TIERS_4YR = [(0, 100, 8), (100, 500, 7), (500, 1000, "6.5"), (1000, None, 6)]
_TIERS_COL = [(0, 100, 9), (100, 500, 8), (500, 1000, "7.5"), (1000, None, 7)]

DROPOUT_THRESHOLDS: list[tuple] = (
    [("4YEAR", mn, mx, v) for (mn, mx, v) in _TIERS_4YR]
    + [("GRAD_SCHOOL", mn, mx, v) for (mn, mx, v) in _TIERS_4YR]
    + [("COLLEGE", mn, mx, v) for (mn, mx, v) in _TIERS_COL]
)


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
    ind = pg_insert(Indicator).values(
        code=DROPOUT_RATE, name_kr="중도탈락률", name_en="Dropout Rate", is_mandatory=False
    )
    ind = ind.on_conflict_do_update(
        index_elements=[Indicator.code],
        set_={
            "name_kr": ind.excluded.name_kr,
            "name_en": ind.excluded.name_en,
            "is_mandatory": ind.excluded.is_mandatory,
        },
    )
    await session.execute(ind)

    rows = [
        dict(
            indicator_code=DROPOUT_RATE,
            certification_status="CERTIFIED",
            school_type=school,
            region=None,
            applicant_type=None,
            min_students=mn,
            max_students=mx,
            judge_type="RATIO",
            comparator="LT",
            threshold_value=Decimal(str(v)),
            required_grade=None,
            effective_year=EFFECTIVE_YEAR,
            note=None,
        )
        for (school, mn, mx, v) in DROPOUT_THRESHOLDS
    ]
    thr = pg_insert(IndicatorThreshold).values(rows)
    thr = thr.on_conflict_do_update(
        constraint="uq_indicator_thresholds",
        set_={
            "max_students": thr.excluded.max_students,
            "judge_type": thr.excluded.judge_type,
            "comparator": thr.excluded.comparator,
            "threshold_value": thr.excluded.threshold_value,
        },
    )
    await session.execute(thr)
    return len(rows)


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            n = await seed(session)
            await session.commit()
            total = await session.scalar(
                select(func.count()).select_from(IndicatorThreshold).where(
                    IndicatorThreshold.indicator_code == DROPOUT_RATE
                )
            )
        print(f"Seeded DROPOUT_RATE: 1 indicator, {total} thresholds (expected {n}).")
        if total != n:
            raise SystemExit("threshold count mismatch")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
