"""Verify the seeded law-education threshold (>= 60%) at the GTE boundary.

Prereq: seeds/law_education.py loaded.
  docker compose ... exec backend python scripts/verify_law_education.py
Exit 0 = all match; 1 = mismatch.
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.services.rule_engine import evaluate_ratio_indicator

KOREAN_LAW_EDU = "KOREAN_LAW_EDU"
EVAL_YEAR = 2026

# (school, enrolled, completed, expected_passed)  — GTE 60
CASES = [
    ("4YEAR", 250, 165, True),    # 66.0% >= 60
    ("4YEAR", 250, 150, True),    # 60.0% >= 60  (boundary: GTE passes)
    ("4YEAR", 250, 149, False),   # 59.6% <  60
    ("COLLEGE", 250, 150, True),  # universal -> same 60 for college
    ("COLLEGE", 250, 149, False),
    ("GRAD_SCHOOL", 250, 150, True),
    ("GRAD_SCHOOL", 500, 299, False),  # 59.8% < 60
    ("GRAD_SCHOOL", 500, 300, True),   # 60.0% >= 60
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


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    fails = []
    try:
        async with Session() as session:
            for school, enrolled, completed, expected in CASES:
                v = await evaluate_ratio_indicator(
                    session,
                    code=KOREAN_LAW_EDU,
                    cert="CERTIFIED",
                    school=school,
                    denominator=enrolled,
                    numerator=completed,
                    eval_year=EVAL_YEAR,
                )
                if not (v.matched and v.passed == expected):
                    fails.append(
                        f"{school} n={enrolled} done={completed}: matched={v.matched} "
                        f"passed={v.passed} value={v.calculated_value} expected={expected}"
                    )
    finally:
        await engine.dispose()

    print(f"Checked {len(CASES)} law-education boundary cases.")
    if fails:
        print(f"MISMATCHES: {len(fails)}")
        for f in fails:
            print("  -", f)
        sys.exit(1)
    print("ALL LAW-EDUCATION BOUNDARY CASES MATCH (>= 60%).")


if __name__ == "__main__":
    asyncio.run(main())
