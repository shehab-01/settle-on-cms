"""Seed the ILLEGAL_STAY indicator, its 26 threshold rows, and the >=5%
investigation risk rule.

Source of truth: frontend/src/lib/rule-engine.ts `THRESHOLD_TABLE` (transcribed
verbatim below). This migrates that hardcoded array INTO the DB so the backend
engine is data-driven while producing identical verdicts.

Idempotent — safe to re-run:
  * indicators: upsert on (code).
  * indicator_thresholds: upsert on the uq_indicator_thresholds natural key
    (preserves row ids, so indicator_results.threshold_id FKs stay valid).
  * risk_status_rules: delete this indicator's rows, then insert (nothing FKs it).

Run inside the backend container (DATABASE_URL is injected there):
  docker compose -f docker-compose.yml -f docker-compose.local.yml \
      exec backend python seeds/illegal_stay.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from decimal import Decimal

# Make the backend project root (/app) importable when this file is run
# directly (`python seeds/illegal_stay.py`); Python otherwise only puts the
# seeds/ directory on sys.path, so `import models` would fail.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from models.rule_engine import Indicator, IndicatorThreshold, RiskStatusRule

ILLEGAL_STAY = "ILLEGAL_STAY"

# The illegal-stay standard does not vary by year in the CEO doc; seed it as
# "in force since 2025" and let the engine's `effective_year <= eval_year`
# resolution apply it to 2026 (and later) evaluations.
EFFECTIVE_YEAR = 2025

# (cert, school, min, max, judge, comparator, value) — verbatim from
# rule-engine.ts THRESHOLD_TABLE. max=None means unlimited.
ILLEGAL_STAY_THRESHOLDS: list[tuple] = [
    ("CERTIFIED", "4YEAR", 0, 50, "COUNT", "LTE", 1),
    ("CERTIFIED", "4YEAR", 50, 100, "COUNT", "LTE", 2),
    ("CERTIFIED", "4YEAR", 100, 150, "COUNT", "LTE", 3),
    ("CERTIFIED", "4YEAR", 150, 1000, "RATIO", "LT", 2),
    ("CERTIFIED", "4YEAR", 1000, None, "RATIO", "LT", 1),
    ("CERTIFIED", "COLLEGE", 0, 30, "COUNT", "LTE", 1),
    ("CERTIFIED", "COLLEGE", 30, 100, "COUNT", "LTE", 2),
    ("CERTIFIED", "COLLEGE", 100, 150, "COUNT", "LTE", 3),
    ("CERTIFIED", "COLLEGE", 150, 1000, "RATIO", "LT", 2),
    ("CERTIFIED", "COLLEGE", 1000, None, "RATIO", "LT", 1),
    ("CERTIFIED", "GRAD_SCHOOL", 0, 50, "COUNT", "LTE", 1),
    ("CERTIFIED", "GRAD_SCHOOL", 50, 100, "COUNT", "LTE", 2),
    ("CERTIFIED", "GRAD_SCHOOL", 100, 150, "COUNT", "LTE", 3),
    ("CERTIFIED", "GRAD_SCHOOL", 150, 1000, "RATIO", "LT", 2),
    ("CERTIFIED", "GRAD_SCHOOL", 1000, None, "RATIO", "LT", 1),
    ("NOT_CERTIFIED", "4YEAR", 0, 20, "COUNT", "LT", 2),
    ("NOT_CERTIFIED", "4YEAR", 20, 30, "COUNT", "LT", 3),
    ("NOT_CERTIFIED", "4YEAR", 30, None, "RATIO", "LT", 5),
    ("NOT_CERTIFIED", "COLLEGE", 0, 20, "COUNT", "LT", 2),
    ("NOT_CERTIFIED", "COLLEGE", 20, 30, "COUNT", "LT", 3),
    ("NOT_CERTIFIED", "COLLEGE", 30, 300, "RATIO", "LT", 8),
    ("NOT_CERTIFIED", "COLLEGE", 300, None, "RATIO", "LT", 5),
    ("NOT_CERTIFIED", "GRAD_SCHOOL", 0, 20, "COUNT", "LT", 2),
    ("NOT_CERTIFIED", "GRAD_SCHOOL", 20, 30, "COUNT", "LT", 3),
    ("NOT_CERTIFIED", "GRAD_SCHOOL", 30, 300, "RATIO", "LT", 8),
    ("NOT_CERTIFIED", "GRAD_SCHOOL", 300, None, "RATIO", "LT", 5),
]


def _sync_to_async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit(
            "DATABASE_URL is not set. Run this inside the backend container:\n"
            "  docker compose -f docker-compose.yml -f docker-compose.local.yml "
            "exec backend python seeds/illegal_stay.py"
        )
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


async def seed(session: AsyncSession) -> None:
    # 1) Indicator (upsert on code).
    ind = pg_insert(Indicator).values(
        code=ILLEGAL_STAY,
        name_kr="불법체류율",
        name_en="Illegal Overstay Rate",
        is_mandatory=True,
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

    # 2) Thresholds (upsert on the natural key; preserves ids).
    rows = [
        dict(
            indicator_code=ILLEGAL_STAY,
            certification_status=cert,
            school_type=school,
            region=None,
            applicant_type=None,
            min_students=mn,
            max_students=mx,
            judge_type=judge,
            comparator=cmp,
            threshold_value=Decimal(val),
            required_grade=None,
            effective_year=EFFECTIVE_YEAR,
            note=None,
        )
        for (cert, school, mn, mx, judge, cmp, val) in ILLEGAL_STAY_THRESHOLDS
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

    # 3) Risk rule: >= 5% => INVESTIGATION_RISK, all school types / sizes.
    await session.execute(
        delete(RiskStatusRule).where(RiskStatusRule.indicator_code == ILLEGAL_STAY)
    )
    await session.execute(
        pg_insert(RiskStatusRule).values(
            indicator_code=ILLEGAL_STAY,
            status_code="INVESTIGATION_RISK",
            comparator="GTE",
            threshold_value=Decimal(5),
            school_type=None,
            min_students=None,
            max_students=None,
            effective_year=EFFECTIVE_YEAR,
        )
    )


async def main() -> None:
    engine = create_async_engine(_sync_to_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            await seed(session)
            await session.commit()

            thr_count = await session.scalar(
                select(func.count())
                .select_from(IndicatorThreshold)
                .where(IndicatorThreshold.indicator_code == ILLEGAL_STAY)
            )
            rule_count = await session.scalar(
                select(func.count())
                .select_from(RiskStatusRule)
                .where(RiskStatusRule.indicator_code == ILLEGAL_STAY)
            )
        print(
            f"Seeded ILLEGAL_STAY: 1 indicator, {thr_count} thresholds "
            f"(expected {len(ILLEGAL_STAY_THRESHOLDS)}), {rule_count} risk rule(s)."
        )
        if thr_count != len(ILLEGAL_STAY_THRESHOLDS):
            raise SystemExit("Threshold count mismatch — investigate.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
