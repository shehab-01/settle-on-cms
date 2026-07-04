"""Verify the seeded LANGUAGE thresholds: applicant_type, year resolution,
required_grade, and the GTE rate boundary.

Prereq: seeds/language.py loaded.
  docker compose ... exec backend python scripts/verify_language.py
Exit 0 = all match; 1 = mismatch.
"""

from __future__ import annotations

import asyncio
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.services.rule_engine import compare, resolve_threshold

LANGUAGE = "LANGUAGE"

# threshold-resolution cases: (school, applicant_type, eval_year,
#                              expected_threshold, expected_grade)
RESOLVE_CASES = [
    ("4YEAR", "NEW", 2026, 40, "TOPIK_3"),
    ("4YEAR", "NEW", 2025, 30, "TOPIK_3"),   # year resolution: old bar
    ("4YEAR", "ENROLLED", 2026, 40, "TOPIK_4"),
    ("COLLEGE", "NEW", 2026, 40, "TOPIK_2"),      # vocational: lower grade
    ("COLLEGE", "ENROLLED", 2026, 40, "TOPIK_3"),
    ("GRAD_SCHOOL", "NEW", 2026, 40, "TOPIK_3"),
    ("GRAD_SCHOOL", "ENROLLED", 2026, 40, "TOPIK_4"),
]

# rate boundary cases (GTE 40): (value, expected_passed)
RATE_CASES = [(Decimal("44"), True), (Decimal("40"), True), (Decimal("36"), False)]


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
    fails = []
    try:
        async with Session() as session:
            for school, at, year, exp_thr, exp_grade in RESOLVE_CASES:
                row = await resolve_threshold(
                    session, code=LANGUAGE, cert="CERTIFIED", school=school,
                    count=250, eval_year=year, applicant_type=at,
                )
                if row is None:
                    fails.append(f"{school}/{at}/{year}: no threshold resolved")
                    continue
                if int(row.threshold_value) != exp_thr or row.required_grade != exp_grade:
                    fails.append(
                        f"{school}/{at}/{year}: got thr={row.threshold_value} "
                        f"grade={row.required_grade} expected {exp_thr}/{exp_grade}"
                    )
            for value, expected in RATE_CASES:
                if compare(value, "GTE", Decimal("40")) != expected:
                    fails.append(f"rate {value} GTE 40 != {expected}")
    finally:
        await engine.dispose()

    print(f"Checked {len(RESOLVE_CASES)} resolution + {len(RATE_CASES)} rate cases.")
    if fails:
        print(f"MISMATCHES: {len(fails)}")
        for f in fails:
            print("  -", f)
        sys.exit(1)
    print("ALL LANGUAGE CASES MATCH (grade + year resolution + GTE boundary).")


if __name__ == "__main__":
    asyncio.run(main())
