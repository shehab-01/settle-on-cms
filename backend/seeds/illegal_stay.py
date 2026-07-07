"""Seed the ILLEGAL_STAY indicator, its threshold rows (incl. the 중도탈락 통과
시 완화 기준), and the banded INVESTIGATION_RISK rules.

Thresholds follow the 2025 편람 (4주기) 학위과정 tables: CERTIFIED 인증유지
기준 (p.18-19/24) and NOT_CERTIFIED 실태조사 기본요건 (p.105-106), normalized so
passed=True always means "meets the bar / not deficient".

RELAXED rows (applicant_type='RELAXED'): 편람 각주 — 중도탈락률 지표 통과 대학은
학위과정 불법체류율 3% 미만(재적 200명 미만 시 4%) 시 기본요건 통과 가능. The
summary applies these when the regular band fails but dropout passed.

INVESTIGATION_RISK rules mirror the 실태조사 ratio bands ("if surveyed today,
you'd be flagged"): 4YEAR ≥30명 → ≥5%; COLLEGE/GRAD 30~300명 → ≥8%, ≥300명 → ≥5%.
Schools below the ratio bands (COUNT 구간) are covered by the CERTIFICATION_RISK
fallback in classify_risk — a blanket ≥5% rule would wrongly flag e.g. 1 확정 in
10 재적, which passes the certified COUNT bar.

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

# 중도탈락 통과 시 완화 기준 (CERTIFIED only) — resolved with
# applicant_type='RELAXED' so the rows never collide with the regular bands.
# (school, min, max, value) — RATIO / LT.
RELAXED_THRESHOLDS: list[tuple] = [
    (school, mn, mx, v)
    for school in ("4YEAR", "COLLEGE", "GRAD_SCHOOL")
    for (mn, mx, v) in ((0, 200, 4), (200, None, 3))
]

# INVESTIGATION_RISK ratio bands (실태조사 기본요건과 동일 서열).
# (school, min, max, value) — GTE.
INVESTIGATION_RULES: list[tuple] = [
    ("4YEAR", 30, None, 5),
    ("COLLEGE", 30, 300, 8),
    ("COLLEGE", 300, None, 5),
    ("GRAD_SCHOOL", 30, 300, 8),
    ("GRAD_SCHOOL", 300, None, 5),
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
    ] + [
        dict(
            indicator_code=ILLEGAL_STAY,
            certification_status="CERTIFIED",
            school_type=school,
            region=None,
            applicant_type="RELAXED",
            min_students=mn,
            max_students=mx,
            judge_type="RATIO",
            comparator="LT",
            threshold_value=Decimal(val),
            required_grade=None,
            effective_year=EFFECTIVE_YEAR,
            note="중도탈락률 통과 시 완화 기준 (편람 p.18)",
        )
        for (school, mn, mx, val) in RELAXED_THRESHOLDS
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

    # 3) Risk rules: banded to the 실태조사 ratio 기준 (replaces the old blanket
    #    >=5% rule, which mis-flagged COUNT-band schools and 5~8% COLLEGE/GRAD).
    await session.execute(
        delete(RiskStatusRule).where(RiskStatusRule.indicator_code == ILLEGAL_STAY)
    )
    await session.execute(
        pg_insert(RiskStatusRule).values(
            [
                dict(
                    indicator_code=ILLEGAL_STAY,
                    status_code="INVESTIGATION_RISK",
                    comparator="GTE",
                    threshold_value=Decimal(val),
                    school_type=school,
                    min_students=mn,
                    max_students=mx,
                    effective_year=EFFECTIVE_YEAR,
                )
                for (school, mn, mx, val) in INVESTIGATION_RULES
            ]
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
        expected = len(ILLEGAL_STAY_THRESHOLDS) + len(RELAXED_THRESHOLDS)
        print(
            f"Seeded ILLEGAL_STAY: 1 indicator, {thr_count} thresholds "
            f"(expected {expected}), {rule_count} risk rule(s) "
            f"(expected {len(INVESTIGATION_RULES)})."
        )
        if thr_count != expected or rule_count != len(INVESTIGATION_RULES):
            raise SystemExit("Threshold/rule count mismatch — investigate.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
