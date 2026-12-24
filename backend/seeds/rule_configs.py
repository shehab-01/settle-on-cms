"""Seed the national v2.3 Rule Engine rows (rule_configs, tenant_id NULL) from the core's YAML.

Source: backend/ieqas/rules/seed/rule_configs_{year}.yaml, one file per 평가연도 (2025 and 2027 list only what differs
from 2026, WO-R5; the table holds each year's complete set). 2026 is the rule table of work order v2.3
(부록 A 'RuleEngine키' + 편람 pages; tests/test_rules_seed.py checks it against the mapping
workbook). The national rows for that year and course type are replaced as a whole, so a YAML
edit is applied by re-running this; school-specific overrides (tenant_id set) are kept.

Idempotent. Run inside the backend container:
  docker compose ... exec backend python seeds/rule_configs.py [year]      (default: every year)
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ieqas.domain import COURSE_DEGREE
from ieqas.rules.engine import RuleSet
from ieqas.rules.loader import load_seed_rules, rule_fields, rule_from_row, seed_years
from models.ieqas import RuleConfig


def _async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit("DATABASE_URL not set (run inside the backend container).")
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


def _national(year: int):
    return (
        RuleConfig.tenant_id.is_(None),
        RuleConfig.year == year,
        RuleConfig.course_type == COURSE_DEGREE,
    )


async def seed(session, year: int) -> int:
    rules = load_seed_rules(year)
    if any(r.tenant_id is not None or r.course_type != COURSE_DEGREE for r in rules):
        raise SystemExit("the seed file must hold national degree-course rules only")
    await session.execute(delete(RuleConfig).where(*_national(year)))
    await session.execute(pg_insert(RuleConfig).values([rule_fields(r) for r in rules]))
    return len(rules)


async def _stored(session, year: int) -> list:
    rows = (await session.scalars(select(RuleConfig).where(*_national(year)))).all()
    return sorted((rule_from_row(r) for r in rows), key=lambda r: r.rule_key)


async def is_current(session, year: int) -> bool:
    """Whether the stored rows equal the year's file."""
    return await _stored(session, year) == sorted(load_seed_rules(year), key=lambda r: r.rule_key)


async def check(session, year: int, expected: int) -> None:
    """Stored rows read back into the core equal the YAML, and resolve like the seed RuleSet."""
    stored = await _stored(session, year)
    if len(stored) != expected:
        raise SystemExit(f"stored {len(stored)} national rules, expected {expected}")
    if stored != sorted(load_seed_rules(year), key=lambda r: r.rule_key):
        raise SystemExit("stored rules differ from the seed file after a round trip")
    # One lookup per track as a smoke test of the key columns (track / school_type / '*').
    for track in ("new", "monitoring", "survey"):
        RuleSet(stored, track=track, school_type="univ4", course_type=COURSE_DEGREE, year=year).get(
            "LAW_EDU", variant="", param=""
        )


async def main(years: list[int]) -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            counts = {year: await seed(session, year) for year in years}
            await session.commit()
            for year, n in counts.items():
                await check(session, year, n)
            overrides = await session.scalar(
                select(func.count()).select_from(RuleConfig).where(RuleConfig.tenant_id.is_not(None))
            )
        for year, n in counts.items():
            print(f"Seeded rule_configs {year}: {n} national rules (school overrides kept: {overrides}).")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main([int(sys.argv[1])] if len(sys.argv) > 1 else seed_years()))
