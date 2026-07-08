"""Readiness-score verification — runs api.services.home.home_summary against
the demo tenant (read-only) and prints the breakdown next to the raw indicator
values so the rubric can be hand-checked against docs/calc-check.md.

With the calc-check dataset loaded (10-student scenario) the expected bars are
16 / 0 / 14 / 13 / 0 → total 43, status 'warning' (mandatory passes, 2/4 core).

Run inside the backend container:  python scripts/verify_home_summary.py
Exit 0 = internal consistency assertions hold.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.services.home import home_summary
from api.services.summary import certification_summary
from models.foundation import Tenant

SLUG = os.environ.get("VERIFY_TENANT_SLUG", "gangseo")


async def main() -> int:
    from database import DATABASE_URL

    engine = create_async_engine(DATABASE_URL)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        tenant = (
            await session.execute(select(Tenant).where(Tenant.slug == SLUG))
        ).scalar_one_or_none()
        if tenant is None:
            print(f"tenant '{SLUG}' not found")
            return 1

        summary = await certification_summary(
            session, tenant_id=tenant.id, eval_year=tenant.eval_year
        )
        home = await home_summary(
            session, tenant_id=tenant.id, eval_year=tenant.eval_year
        )

    print("── raw indicator values (from certification_summary) ──")
    def show(name, ind):
        if ind is None:
            print(f"  {name:14s}  (no data)")
            return
        print(
            f"  {name:14s}  {ind['value_label'] or ind['value']:>10s}"
            f"  vs {ind['threshold_label'] or '?':12s}"
            f"  passed={ind['passed']}  risk={ind['risk_status']}"
        )

    show("불법체류율", summary["mandatory"]["illegal_stay"])
    show("중도탈락률", summary["core"]["dropout"])
    show("등록금부담률", summary["core"]["tuition"])
    show("법령이수율", summary["core"]["law_education"])
    show("언어(신입)", summary["core"]["language"]["new"])
    show("언어(재학)", summary["core"]["language"]["enrolled"])
    print(
        f"  mandatory={summary['mandatory']['passed']}"
        f"  core={summary['core']['passed_count']}/4"
        f"  certified={summary['certified']}"
    )

    print("\n── home_summary ──")
    print(json.dumps(home, ensure_ascii=False, indent=2, default=str))

    # internal consistency
    bars = home["bars"]
    assert len(bars) == 5, "expected 5 bars"
    for b in bars:
        if b["has_data"]:
            assert 0 <= b["score"] <= 20, f"bar {b['key']} out of range: {b['score']}"
            if b["passed"]:
                assert b["score"] >= 13, f"passing bar {b['key']} scored < 13"
            else:
                assert b["score"] <= 12, f"failing bar {b['key']} scored > 12"
    if home["data_complete"]:
        raw_sum = sum(b["score"] for b in bars)
        if not summary["mandatory"]["passed"]:
            assert home["score"] == min(raw_sum, 59), "mandatory cap not applied"
        else:
            assert home["score"] == raw_sum, "score != sum of bars"
    else:
        assert home["score"] is None, "incomplete data must not produce a score"
    print("\nOK — internal consistency assertions hold.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
