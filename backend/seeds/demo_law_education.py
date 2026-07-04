"""Demo law-education data — Gangseo.

Seeds 165 students who COMPLETED + 15 who did NOT. Numerator = completed = 165,
denominator = enrollment_count (250) -> 66.0% -> PASS (>= 60%).

Prereq: seeds/demo_gangseo.py (tenant). Idempotent (bulk upsert).
  docker compose ... exec backend python seeds/demo_law_education.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models.domain import LawEducationCompletion, Student
from models.foundation import Tenant

TENANT_SLUG = "gangseo"
N_COMPLETED = 165
N_NOT_COMPLETED = 15

_NATIONS = ["베트남", "중국", "우즈베키스탄", "몽골", "네팔", "일본"]
_DEPTS = ["경영학과", "컴퓨터공학과", "전자공학과", "호텔경영학과", "디자인학과"]


def _async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit("DATABASE_URL not set (run inside the backend container).")
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


async def seed(session) -> tuple[int, int]:
    tenant_id = await session.scalar(select(Tenant.id).where(Tenant.slug == TENANT_SLUG))
    if tenant_id is None:
        raise SystemExit("Tenant 'gangseo' not found. Run seeds/demo_gangseo.py first.")

    total = N_COMPLETED + N_NOT_COMPLETED
    student_rows = []
    lawedu_rows = []
    for i in range(total):
        sno = f"2025{i:04d}"
        completed = i < N_COMPLETED
        student_rows.append(
            dict(
                tenant_id=tenant_id,
                student_no=sno,
                name=f"LawEd {i:03d}",
                nationality=_NATIONS[i % len(_NATIONS)],
                department=_DEPTS[i % len(_DEPTS)],
                degree_program="UNDERGRAD",
                academic_status="ENROLLED",
                visa_type="D-2",
            )
        )
        lawedu_rows.append(
            dict(
                tenant_id=tenant_id,
                student_no=sno,
                completed=completed,
                education_date=date(2026, 4, 15) if completed else None,
                education_hours=1 if completed else None,
            )
        )

    st = pg_insert(Student).values(student_rows)
    st = st.on_conflict_do_update(
        constraint="uq_students_tenant_no",
        set_={"name": st.excluded.name, "academic_status": st.excluded.academic_status},
    )
    await session.execute(st)

    le = pg_insert(LawEducationCompletion).values(lawedu_rows)
    le = le.on_conflict_do_update(
        constraint="uq_lawedu_tenant_student",
        set_={
            "completed": le.excluded.completed,
            "education_date": le.excluded.education_date,
            "education_hours": le.excluded.education_hours,
        },
    )
    await session.execute(le)
    return N_COMPLETED, N_NOT_COMPLETED


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            done, not_done = await seed(session)
            await session.commit()
        print(
            f"Seeded law-education for 'gangseo': {done} completed + {not_done} "
            f"not-completed. Rate = {done}/250 = {done / 250 * 100:.1f}%."
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
