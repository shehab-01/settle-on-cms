"""Verify the seeded tuition thresholds (region-varying, GTE) at boundaries.

Prereq: seeds/tuition.py loaded.
  docker compose ... exec backend python scripts/verify_tuition.py
Exit 0 = all match; 1 = mismatch.
"""

from __future__ import annotations

import asyncio
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.services.rule_engine import TUITION_BURDEN, evaluate_ratio_indicator

EVAL_YEAR = 2026

# (school, region, foreign_avg, domestic_avg, expected_passed)
# ratio = foreign/domestic*100. metro 4yr/grad >= 80; non_metro & college >= 70.
CASES = [
    ("4YEAR", "METRO", 80, 100, True),      # 80.0% >= 80
    ("4YEAR", "METRO", 79, 100, False),     # 79.0% <  80
    ("4YEAR", "NON_METRO", 70, 100, True),  # 70.0% >= 70
    ("4YEAR", "NON_METRO", 69, 100, False),
    ("GRAD_SCHOOL", "METRO", 80, 100, True),
    ("GRAD_SCHOOL", "METRO", 79, 100, False),
    ("COLLEGE", "METRO", 70, 100, True),    # college metro >= 70 (not 80)
    ("COLLEGE", "METRO", 69, 100, False),
    ("COLLEGE", "NON_METRO", 70, 100, True),
    # the Gangseo demo: metro 4yr, 3.28M / 4M = 82% -> PASS
    ("4YEAR", "METRO", 3280000, 4000000, True),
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
            for school, region, fa, da, expected in CASES:
                v = await evaluate_ratio_indicator(
                    session,
                    code=TUITION_BURDEN,
                    cert="CERTIFIED",
                    school=school,
                    numerator=Decimal(fa),
                    denominator=Decimal(da),
                    bucket_count=250,
                    region=region,
                    eval_year=EVAL_YEAR,
                )
                if not (v.matched and v.passed == expected):
                    fails.append(
                        f"{school}/{region} {fa}/{da}: matched={v.matched} "
                        f"passed={v.passed} value={v.calculated_value} expected={expected}"
                    )
    finally:
        await engine.dispose()

    print(f"Checked {len(CASES)} tuition boundary cases.")
    if fails:
        print(f"MISMATCHES: {len(fails)}")
        for f in fails:
            print("  -", f)
        sys.exit(1)
    print("ALL TUITION BOUNDARY CASES MATCH (region-varying, GTE).")


if __name__ == "__main__":
    asyncio.run(main())
