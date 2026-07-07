"""Verify the seeded dropout thresholds produce correct verdicts at the CEO-doc
boundaries (there is no frontend rule-engine to compare against for dropout).

Prereq: seeds/dropout.py loaded.
Run inside the backend container:
  docker compose ... exec backend python scripts/verify_dropout.py
Exit 0 = all match; 1 = mismatch.
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.services.rule_engine import DROPOUT_RATE, evaluate_ratio_indicator

# (school, enrolled, dropouts, expected_passed)  — computed from the doc table
CASES = [
    # 4YEAR: <100 <8 | 100-500 <7 | 500-1000 <6.5 | >=1000 <6
    ("4YEAR", 80, 6, True),    # 7.50% < 8
    ("4YEAR", 80, 7, False),   # 8.75% !< 8
    ("4YEAR", 250, 16, True),  # 6.40% < 7  (the Gangseo demo)
    ("4YEAR", 250, 18, False), # 7.20% !< 7
    ("4YEAR", 800, 51, True),  # 6.375% < 6.5
    ("4YEAR", 800, 52, False), # 6.50% !< 6.5
    ("4YEAR", 1200, 71, True), # 5.916% < 6
    ("4YEAR", 1200, 72, False),# 6.00% !< 6
    # COLLEGE (+1%p): <100 <9 | 100-500 <8 | 500-1000 <7.5 | >=1000 <7
    ("COLLEGE", 250, 19, True),  # 7.60% < 8
    ("COLLEGE", 250, 20, False), # 8.00% !< 8
    # GRAD_SCHOOL shares 4YEAR numbers
    ("GRAD_SCHOOL", 250, 17, True),  # 6.80% < 7
    ("GRAD_SCHOOL", 250, 18, False), # 7.20% !< 7
]

EVAL_YEAR = 2026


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
            for school, enrolled, dropouts, expected in CASES:
                v = await evaluate_ratio_indicator(
                    session,
                    code=DROPOUT_RATE,
                    cert="CERTIFIED",
                    school=school,
                    denominator=enrolled,
                    numerator=dropouts,
                    eval_year=EVAL_YEAR,
                )
                ok = v.matched and v.passed == expected
                if not ok:
                    fails.append(
                        f"{school} n={enrolled} drop={dropouts}: got "
                        f"matched={v.matched} passed={v.passed} "
                        f"(value={v.calculated_value}) expected passed={expected}"
                    )
    finally:
        await engine.dispose()

    print(f"Checked {len(CASES)} dropout boundary cases.")
    if fails:
        print(f"MISMATCHES: {len(fails)}")
        for f in fails:
            print("  -", f)
        sys.exit(1)
    print("ALL DROPOUT BOUNDARY CASES MATCH the CEO-doc thresholds.")


if __name__ == "__main__":
    asyncio.run(main())
