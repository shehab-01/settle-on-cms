"""Demo tuition data — Gangseo.

Sets the domestic baseline and seeds 30 foreign tuition records so:
  domestic avg net = 4,000,000
  foreign avg net  = 3,280,000  (paid 4,000,000 - scholarship 720,000)
  ratio = 3,280,000 / 4,000,000 = 82.00%  -> PASS (>= 80% metro)

Prereq: seeds/demo_gangseo.py (tenant). Idempotent (bulk upsert).
  docker compose ... exec backend python seeds/demo_tuition.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models.domain import Student, TuitionRecord
from models.foundation import Tenant

TENANT_SLUG = "gangseo"
N_STUDENTS = 30
DOMESTIC_AVG = Decimal("4000000")
PAID = Decimal("4000000")
SCHOLARSHIP = Decimal("720000")  # -> net 3,280,000 -> 82%

_NATIONS = ["베트남", "중국", "우즈베키스탄", "몽골", "네팔"]
_DEPTS = ["경영학과", "컴퓨터공학과", "전자공학과", "호텔경영학과"]


def _async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit("DATABASE_URL not set (run inside the backend container).")
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


async def seed(session) -> int:
    tenant_id = await session.scalar(select(Tenant.id).where(Tenant.slug == TENANT_SLUG))
    if tenant_id is None:
        raise SystemExit("Tenant 'gangseo' not found. Run seeds/demo_gangseo.py first.")

    # domestic baseline (대학 기준 설정)
    await session.execute(
        update(Tenant).where(Tenant.id == tenant_id).values(
            domestic_avg_net_tuition=DOMESTIC_AVG
        )
    )

    student_rows, tuition_rows = [], []
    for i in range(N_STUDENTS):
        sno = f"2026{5000 + i:04d}"
        student_rows.append(
            dict(
                tenant_id=tenant_id, student_no=sno, name=f"Tuition {i:02d}",
                nationality=_NATIONS[i % len(_NATIONS)],
                department=_DEPTS[i % len(_DEPTS)], degree_program="UNDERGRAD",
                academic_status="ENROLLED", visa_type="D-2",
            )
        )
        tuition_rows.append(
            dict(
                tenant_id=tenant_id, student_no=sno,
                tuition_paid=PAID, scholarship=SCHOLARSHIP, semester="2026-1",
            )
        )

    st = pg_insert(Student).values(student_rows)
    st = st.on_conflict_do_update(
        constraint="uq_students_tenant_no",
        set_={"name": st.excluded.name, "academic_status": st.excluded.academic_status},
    )
    await session.execute(st)

    tu = pg_insert(TuitionRecord).values(tuition_rows)
    tu = tu.on_conflict_do_update(
        constraint="uq_tuition_tenant_student",
        set_={
            "tuition_paid": tu.excluded.tuition_paid,
            "scholarship": tu.excluded.scholarship,
            "semester": tu.excluded.semester,
        },
    )
    await session.execute(tu)
    return N_STUDENTS


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            n = await seed(session)
            await session.commit()
        net = PAID - SCHOLARSHIP
        print(
            f"Seeded tuition for 'gangseo': domestic avg {DOMESTIC_AVG}, "
            f"{n} foreign records (net {net} each) -> "
            f"{net / DOMESTIC_AVG * 100:.2f}%."
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
