"""Demo language data — Gangseo (4YEAR).

NEW: 50 students, 18 at TOPIK level 3 (meet >= 3) + 32 at level 2 -> 18/50 = 36%
     -> FAIL (< 40% in 2026).
ENROLLED: 50 students, 22 at level 4 (meet >= 4) + 28 at level 3 -> 22/50 = 44%
     -> PASS (>= 40%).
Overall LANGUAGE -> FAIL (NEW gap).

Prereq: seeds/demo_gangseo.py (tenant). Idempotent (bulk upsert).
  docker compose ... exec backend python seeds/demo_language.py
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.config import DEFAULT_EVAL_YEAR  # noqa: E402
from models.domain import Student, TopikScore
from models.foundation import Tenant

TENANT_SLUG = "gangseo"
_NATIONS = ["베트남", "중국", "우즈베키스탄", "몽골", "네팔"]

# (applicant_type, base_student_no, total, n_meet, meet_level, below_level)
GROUPS = [
    ("NEW", 20272000, 50, 18, 3, 2),       # 18/50 = 36% (meet >= 3)
    ("ENROLLED", 20273000, 50, 22, 4, 3),  # 22/50 = 44% (meet >= 4)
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


async def seed(session) -> dict:
    tenant_id = await session.scalar(select(Tenant.id).where(Tenant.slug == TENANT_SLUG))
    if tenant_id is None:
        raise SystemExit("Tenant 'gangseo' not found. Run seeds/demo_gangseo.py first.")

    student_rows, topik_rows = [], []
    summary = {}
    for at, base, total, meet, meet_lvl, below_lvl in GROUPS:
        for i in range(total):
            sno = str(base + i)
            level = meet_lvl if i < meet else below_lvl
            student_rows.append(
                dict(
                    tenant_id=tenant_id, eval_year=DEFAULT_EVAL_YEAR, student_no=sno,
                    name=f"{at[:3]} {i:02d}", nationality=_NATIONS[i % len(_NATIONS)],
                    department="경영학과", degree_program="UNDERGRAD",
                    academic_status="ENROLLED", visa_type="D-2",
                )
            )
            topik_rows.append(
                dict(
                    tenant_id=tenant_id, eval_year=DEFAULT_EVAL_YEAR, student_no=sno, applicant_type=at,
                    topik_level=level, test_type="TOPIK",
                )
            )
        summary[at] = f"{meet}/{total} = {meet / total * 100:.0f}%"

    st = pg_insert(Student).values(student_rows)
    st = st.on_conflict_do_update(
        constraint="uq_students_tenant_no",
        set_={"name": st.excluded.name, "academic_status": st.excluded.academic_status},
    )
    await session.execute(st)

    tk = pg_insert(TopikScore).values(topik_rows)
    tk = tk.on_conflict_do_update(
        constraint="uq_topik_tenant_student",
        set_={
            "applicant_type": tk.excluded.applicant_type,
            "topik_level": tk.excluded.topik_level,
            "test_type": tk.excluded.test_type,
        },
    )
    await session.execute(tk)
    return summary


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            summary = await seed(session)
            await session.commit()
        print(
            f"Seeded language for 'gangseo': NEW {summary['NEW']}, "
            f"ENROLLED {summary['ENROLLED']}."
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
