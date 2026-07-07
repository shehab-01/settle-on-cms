"""Parity check: the DB-driven engine (api/services/rule_engine.py) must produce
the SAME verdict as the frontend `runSimulation` for every input.

This re-implements the frontend logic in Python (float math, exactly like the TS)
from the SAME threshold table the seed uses, then compares it against the engine
reading the seeded DB rows, across a matrix that hits every enrollment-bucket
boundary and the banded investigation lines (4YEAR ≥30명 → ≥5%; COLLEGE/GRAD
30~300 → ≥8%, ≥300 → ≥5%; COUNT 구간은 비율 위험규칙 없음).

Prereq: run seeds/illegal_stay.py first (this reads thresholds from the DB).
Run inside the backend container:
  docker compose -f docker-compose.yml -f docker-compose.local.yml \
      exec backend python scripts/verify_illegal_stay.py

Exit code 0 = all cases match; 1 = mismatches (details printed).
"""

from __future__ import annotations

import asyncio
import os
import sys

# Make the backend project root (/app) importable when this file is run
# directly (`python scripts/verify_illegal_stay.py`); Python otherwise only puts
# the scripts/ directory on sys.path, so `api`/`seeds` imports would fail.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.services.rule_engine import evaluate_illegal_stay
from seeds.illegal_stay import ILLEGAL_STAY_THRESHOLDS, INVESTIGATION_RULES

EVAL_YEAR = 2026  # demo year; also proves 2025-seeded rows resolve for 2026


# ---- Frontend runSimulation(), mirrored in float (the reference) ------------ #
def _frontend_row(cert: str, school: str, count: int):
    for (c, s, mn, mx, judge, cmp, val) in ILLEGAL_STAY_THRESHOLDS:
        if c == cert and s == school and count >= mn and (mx is None or count < mx):
            return judge, cmp, val
    return None


def _cmp(v: float, cmp: str, t: float) -> bool:
    if cmp == "LT":
        return v < t
    if cmp == "LTE":
        return v <= t
    if cmp == "GT":
        return v > t
    return v >= t


def _investigation_band(school: str, count: int):
    for (s, mn, mx, pct) in INVESTIGATION_RULES:
        if s == school and count >= mn and (mx is None or count < mx):
            return pct
    return None


def frontend_expected(cert: str, school: str, count: int, illegal: int):
    row = _frontend_row(cert, school, count)
    if row is None:
        return None
    judge, cmp, val = row
    value = float(illegal) if judge == "COUNT" else (illegal / count) * 100
    passed = _cmp(value, cmp, val)
    ratio = (illegal / count) * 100 if count else 0.0
    band = _investigation_band(school, count)
    if band is not None and ratio >= band:
        risk = "INVESTIGATION_RISK"
    elif not passed:
        risk = "CERTIFICATION_RISK"
    else:
        risk = "NORMAL"
    return passed, risk


# ---- Case matrix ------------------------------------------------------------ #
COUNTS = [0, 1, 5, 10, 19, 20, 25, 29, 30, 31, 49, 50, 51, 99, 100, 101,
          149, 150, 151, 299, 300, 301, 499, 500, 999, 1000, 1001, 1500]
SCHOOLS = ["4YEAR", "COLLEGE", "GRAD_SCHOOL"]
CERTS = ["CERTIFIED", "NOT_CERTIFIED"]


def _illegals_for(count: int) -> list[int]:
    base = {0, 1, 2, 3, 5, 8}
    if count:
        base |= {
            round(count * 0.05),
            round(count * 0.05) + 1,
            round(count * 0.06),
            round(count * 0.10),
        }
    return sorted(i for i in base if 0 <= i <= max(count, 0) or count == 0 and i <= 8)


def _sync_to_async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit("DATABASE_URL is not set. Run inside the backend container.")
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


async def main() -> None:
    engine = create_async_engine(_sync_to_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)

    total = 0
    mismatches: list[str] = []

    try:
        async with Session() as session:
            for cert in CERTS:
                for school in SCHOOLS:
                    for count in COUNTS:
                        for illegal in _illegals_for(count):
                            total += 1
                            expected = frontend_expected(cert, school, count, illegal)
                            v = await evaluate_illegal_stay(
                                session,
                                cert=cert,
                                school=school,
                                enrolled=count,
                                illegal=illegal,
                                eval_year=EVAL_YEAR,
                            )
                            if expected is None:
                                if v.matched:
                                    mismatches.append(
                                        f"{cert}/{school} n={count} ill={illegal}: "
                                        f"frontend=no-match, engine=matched"
                                    )
                                continue
                            exp_passed, exp_risk = expected
                            if not v.matched:
                                mismatches.append(
                                    f"{cert}/{school} n={count} ill={illegal}: "
                                    f"engine=no-match, frontend=matched"
                                )
                                continue
                            if v.passed != exp_passed or v.risk_status != exp_risk:
                                mismatches.append(
                                    f"{cert}/{school} n={count} ill={illegal}: "
                                    f"engine(passed={v.passed},risk={v.risk_status}) != "
                                    f"frontend(passed={exp_passed},risk={exp_risk})"
                                )
    finally:
        await engine.dispose()

    print(f"Checked {total} cases.")
    if mismatches:
        print(f"MISMATCHES: {len(mismatches)}")
        for line in mismatches[:20]:
            print("  -", line)
        if len(mismatches) > 20:
            print(f"  ... and {len(mismatches) - 20} more")
        sys.exit(1)
    print("ALL CASES MATCH — backend engine is verdict-identical to the frontend.")


if __name__ == "__main__":
    asyncio.run(main())
