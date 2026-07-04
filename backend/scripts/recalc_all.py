"""Recalc every indicator for Gangseo and print the certification summary.

Prereqs: all indicator thresholds seeded + demo data seeded.
  docker compose ... exec backend python scripts/recalc_all.py
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.services.summary import certification_summary, recalc_all
from models.foundation import Tenant

EVAL_YEAR = 2026
TENANT_SLUG = "gangseo"


def _async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit("DATABASE_URL not set (run inside the backend container).")
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


def _mark(passed) -> str:
    return "PASS" if passed else "FAIL"


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            tenant = await session.scalar(select(Tenant).where(Tenant.slug == TENANT_SLUG))
            if tenant is None:
                raise SystemExit("Tenant 'gangseo' not found. Run seeds/demo_gangseo.py first.")
            ran = await recalc_all(session, tenant_id=tenant.id, eval_year=EVAL_YEAR)
            summary = await certification_summary(session, tenant_id=tenant.id, eval_year=EVAL_YEAR)
            await session.commit()

        print("=" * 60)
        print(f" IEQAS Certification Summary — {tenant.name} ({tenant.slug}), {EVAL_YEAR}")
        print("=" * 60)
        for r in ran:
            status = "ok" if r["ok"] else f"ERROR: {r.get('error')}"
            print(f"  recalc {r['indicator']:<16} {status}")
        print("-" * 60)
        m = summary["mandatory"]
        il = m["illegal_stay"] or {}
        print("  [기본요건 / MANDATORY]")
        print(
            f"    illegal_stay   {il.get('value','-')}%  "
            f"risk={il.get('risk_status','-')}  -> {_mark(m['passed'])}"
        )
        core = summary["core"]
        print(f"  [핵심지표 / CORE  ({core['passed_count']}/4, need {core['required']})]")
        for key in ("dropout", "tuition", "law_education"):
            c = core[key] or {}
            print(f"    {key:<14} {c.get('value','-')}%  -> {_mark(core['passed_flags'][key])}")
        ln = core["language"]
        nv = (ln["new"] or {}).get("value", "-")
        ev = (ln["enrolled"] or {}).get("value", "-")
        print(f"    language       NEW {nv}% / ENR {ev}%  -> {_mark(ln['passed'])}")
        print("-" * 60)
        print(f"  CERTIFIED: {summary['certified']}")
        print("=" * 60)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
