"""Seed the KOREAN_LAW_EDU indicator and its threshold rows (CEO doc).

Universal bar, no school-type or size variance. Because the schema keys
thresholds by school_type, we seed one row per school_type (4YEAR / COLLEGE /
GRAD_SCHOOL), each min=0 / max=NULL / RATIO / GTE.

  CERTIFIED:      >= 60% completion
  NOT_CERTIFIED:  >= 40% completion  (deficient below 40%; normalized to the
                  "not deficient" >= bar, consistent with the illegal-stay seed)

Denominator = enrolled foreign baseline (enrollment_count); numerator = students
who completed. Idempotent.
  docker compose ... exec backend python seeds/law_education.py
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

KOREAN_LAW_EDU = "KOREAN_LAW_EDU"
EFFECTIVE_YEAR = 2025
SCHOOL_TYPES = ["4YEAR", "COLLEGE", "GRAD_SCHOOL"]
# (certification_status, completion-rate bar) — comparator always GTE.
LAW_BARS = [("CERTIFIED", 60), ("NOT_CERTIFIED", 40)]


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
        code=KOREAN_LAW_EDU,
        name_kr="한국법령이수율",
        name_en="Korean Law Education Completion",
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
            indicator_code=KOREAN_LAW_EDU,
            certification_status=cert,
            school_type=school,
            region=None,
            applicant_type=None,
            min_students=0,
            max_students=None,
            judge_type="RATIO",
            comparator="GTE",
            threshold_value=Decimal(bar),
            required_grade=None,
            effective_year=EFFECTIVE_YEAR,
            note=None,
        )
        for (cert, bar) in LAW_BARS
        for school in SCHOOL_TYPES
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
                    IndicatorThreshold.indicator_code == KOREAN_LAW_EDU
                )
            )
        print(f"Seeded KOREAN_LAW_EDU: 1 indicator, {total} thresholds (expected {n}).")
        if total != n:
            raise SystemExit("threshold count mismatch")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
