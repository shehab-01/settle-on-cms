"""Seed the national v2.3 Rule Engine rows (rule_configs, tenant_id NULL) from the core's YAML.

Source: backend/ieqas/rules/seed/rule_configs_{year}.yaml, the rule table of work order v2.3
(부록 A 'RuleEngine키' + 편람 pages; tests/test_rules_seed.py checks it against the mapping
workbook). The national rows for that year and course type are replaced as a whole, so a YAML
edit is applied by re-running this; school-specific overrides (tenant_id set) are kept.

Idempotent. Run inside the backend container:
  docker compose ... exec backend python seeds/rule_configs.py [year]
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
from ieqas.rules.loader import load_seed_rules, rule_fields, rule_from_row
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


async def check(session, year: int, expected: int) -> None:
    """Stored rows read back into the core equal the YAML, and resolve like the seed RuleSet."""
    rows = (await session.scalars(select(RuleConfig).where(*_national(year)))).all()
    if len(rows) != expected:
        raise SystemExit(f"stored {len(rows)} national rules, expected {expected}")
    stored = sorted((rule_from_row(r) for r in rows), key=lambda r: r.rule_key)
    seeded = sorted(load_seed_rules(year), key=lambda r: r.rule_key)
    if stored != seeded:
        raise SystemExit("stored rules differ from the seed file after a round trip")
    # One lookup per track as a smoke test of the key columns (track / school_type / '*').
    for track in ("new", "monitoring", "survey"):
        RuleSet(stored, track=track, school_type="univ4", course_type=COURSE_DEGREE, year=year).get(
            "LAW_EDU", variant="", param=""
        )


async def main(year: int) -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            n = await seed(session, year)
            await session.commit()
            await check(session, year, n)
            overrides = await session.scalar(
                select(func.count()).select_from(RuleConfig).where(RuleConfig.tenant_id.is_not(None))
            )
        print(f"Seeded rule_configs {year}: {n} national rules (school overrides kept: {overrides}).")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 2026))
