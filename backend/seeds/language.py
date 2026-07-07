"""Seed the LANGUAGE indicator and its threshold rows (CEO doc).

One indicator code, applicant_type NEW/ENROLLED. required_grade drives the
numerator (who counts as meeting); threshold_value/comparator drive the pass bar.

Required TOPIK grade (both cert statuses):
  NEW:      4YEAR/GRAD_SCHOOL -> TOPIK_3 ; COLLEGE -> TOPIK_2
  ENROLLED: 4YEAR/GRAD_SCHOOL -> TOPIK_4 ; COLLEGE -> TOPIK_3

Completion-rate bar (RATIO, GTE — normalized so passed=True means "meets bar"):
  CERTIFIED:     NEW 2025 >= 30%, 2026+ >= 40% ; ENROLLED >= 40%
  NOT_CERTIFIED: deficient below 2025 <10% / 2026+ <15%; seeded as the
                 "not deficient" >= bar for BOTH applicant types (the standard's
                 not-certified bar does not vary by applicant type).

21 rows total (7 per school). region NULL, RATIO, GTE, min=0/max=NULL. Idempotent.
  docker compose ... exec backend python seeds/language.py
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

LANGUAGE = "LANGUAGE"

# NEW required grade by school type
NEW_GRADE = {"4YEAR": "TOPIK_3", "GRAD_SCHOOL": "TOPIK_3", "COLLEGE": "TOPIK_2"}
ENR_GRADE = {"4YEAR": "TOPIK_4", "GRAD_SCHOOL": "TOPIK_4", "COLLEGE": "TOPIK_3"}
SCHOOLS = ["4YEAR", "GRAD_SCHOOL", "COLLEGE"]


def _rows() -> list[dict]:
    rows = []
    for school in SCHOOLS:
        # CERTIFIED
        # NEW: 2025 -> 30, 2026 -> 40
        for year, val in ((2025, 30), (2026, 40)):
            rows.append(_row("CERTIFIED", school, "NEW", NEW_GRADE[school], val, year))
        # ENROLLED: 40, effective 2025 (covers 2026)
        rows.append(_row("CERTIFIED", school, "ENROLLED", ENR_GRADE[school], 40, 2025))
        # NOT_CERTIFIED: deficiency bar 2025 <10% / 2026+ <15%, normalized to the
        # "not deficient" >= bar; same year-varying bar for both applicant types.
        for at, grade in (("NEW", NEW_GRADE[school]), ("ENROLLED", ENR_GRADE[school])):
            for year, val in ((2025, 10), (2026, 15)):
                rows.append(_row("NOT_CERTIFIED", school, at, grade, val, year))
    return rows


def _row(cert, school, applicant_type, grade, val, year) -> dict:
    return dict(
        indicator_code=LANGUAGE,
        certification_status=cert,
        school_type=school,
        region=None,
        applicant_type=applicant_type,
        min_students=0,
        max_students=None,
        judge_type="RATIO",
        comparator="GTE",
        threshold_value=Decimal(val),
        required_grade=grade,
        effective_year=year,
        note=None,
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
        code=LANGUAGE,
        name_kr="공인언어능력",
        name_en="Certified Language Proficiency",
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

    rows = _rows()
    thr = pg_insert(IndicatorThreshold).values(rows)
    thr = thr.on_conflict_do_update(
        constraint="uq_indicator_thresholds",
        set_={
            "max_students": thr.excluded.max_students,
            "judge_type": thr.excluded.judge_type,
            "comparator": thr.excluded.comparator,
            "threshold_value": thr.excluded.threshold_value,
            "required_grade": thr.excluded.required_grade,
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
                    IndicatorThreshold.indicator_code == LANGUAGE
                )
            )
        print(f"Seeded LANGUAGE: 1 indicator, {total} thresholds (expected {n}).")
        if total != n:
            raise SystemExit("threshold count mismatch")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
