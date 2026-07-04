"""Seed the TUITION_BURDEN indicator and its threshold rows (CEO doc).

CERTIFIED only (like dropout/law-ed). Higher ratio = better, so all GTE
(normalized: passed=True means "meets requirement"). Region matters here.

  4YEAR / GRAD_SCHOOL:  METRO >= 80% | NON_METRO >= 70%
  COLLEGE:              all regions >= 70%  (seeded for both METRO + NON_METRO)

min=0 / max=NULL (no size variance). effective_year 2025. Idempotent.
  docker compose ... exec backend python seeds/tuition.py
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

TUITION_BURDEN = "TUITION_BURDEN"
EFFECTIVE_YEAR = 2025

# (school, region, threshold)
TUITION_THRESHOLDS = [
    ("4YEAR", "METRO", 80),
    ("4YEAR", "NON_METRO", 70),
    ("GRAD_SCHOOL", "METRO", 80),
    ("GRAD_SCHOOL", "NON_METRO", 70),
    ("COLLEGE", "METRO", 70),
    ("COLLEGE", "NON_METRO", 70),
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
    ind = pg_insert(Indicator).values(
        code=TUITION_BURDEN,
        name_kr="등록금부담률",
        name_en="Tuition Burden Ratio",
        is_mandatory=False,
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
            indicator_code=TUITION_BURDEN,
            certification_status="CERTIFIED",
            school_type=school,
            region=region,
            applicant_type=None,
            min_students=0,
            max_students=None,
            judge_type="RATIO",
            comparator="GTE",
            threshold_value=Decimal(v),
            required_grade=None,
            effective_year=EFFECTIVE_YEAR,
            note=None,
        )
        for (school, region, v) in TUITION_THRESHOLDS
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
                    IndicatorThreshold.indicator_code == TUITION_BURDEN
                )
            )
        print(f"Seeded TUITION_BURDEN: 1 indicator, {total} thresholds (expected {n}).")
        if total != n:
            raise SystemExit("threshold count mismatch")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
