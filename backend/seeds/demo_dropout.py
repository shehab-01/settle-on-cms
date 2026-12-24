"""Demo dropout data — Gangseo.

Seeds 16 dropped-out students + dropout_records so recalc yields
16 / 250 = 6.40% -> PASS (< 7%), a 'watch' story.

Prereq: seeds/demo_gangseo.py (tenant). Idempotent.
Run inside the backend container:
  docker compose ... exec backend python seeds/demo_dropout.py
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

from api.config import DEFAULT_EVAL_YEAR  # noqa: E402
from models.domain import DropoutRecord, Student
from models.foundation import Tenant

TENANT_SLUG = "gangseo"
N_DROPOUTS = 16

_NATIONS = ["베트남", "중국", "우즈베키스탄", "몽골", "네팔"]
_DEPTS = ["경영학과", "컴퓨터공학과", "전자공학과", "호텔경영학과", "기계공학과"]
_TYPES = ["자퇴", "제적", "미등록"]
_REASONS = ["학업 부적응", "경제적 사유", "미등록", "본국 귀국", "건강 사유"]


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

    for i in range(N_DROPOUTS):
        sno = f"2023{5000 + i:04d}"
        # student master (status reflects the dropout)
        status = "EXPELLED" if _TYPES[i % 3] == "제적" else "LEAVE"
        st = pg_insert(Student).values(
            tenant_id=tenant_id, eval_year=DEFAULT_EVAL_YEAR,
            student_no=sno,
            name=f"Dropout {i + 1:02d}",
            nationality=_NATIONS[i % len(_NATIONS)],
            department=_DEPTS[i % len(_DEPTS)],
            degree_program="UNDERGRAD",
            academic_status=status,
            visa_type="D-2",
        )
        st = st.on_conflict_do_update(
            constraint="uq_students_tenant_no",
            set_={"academic_status": st.excluded.academic_status},
        )
        await session.execute(st)

        # dropout record
        dr = pg_insert(DropoutRecord).values(
            tenant_id=tenant_id, eval_year=DEFAULT_EVAL_YEAR,
            student_no=sno,
            dropout_date=date(2025, 9, 1) + _days(i),
            dropout_type=_TYPES[i % 3],
            reason=_REASONS[i % len(_REASONS)],
        )
        dr = dr.on_conflict_do_update(
            constraint="uq_dropout_tenant_student",
            set_={
                "dropout_date": dr.excluded.dropout_date,
                "dropout_type": dr.excluded.dropout_type,
                "reason": dr.excluded.reason,
            },
        )
        await session.execute(dr)

    return N_DROPOUTS


def _days(i: int):
    from datetime import timedelta

    return timedelta(days=i * 9)


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            n = await seed(session)
            await session.commit()
        print(f"Seeded {n} dropped-out students + dropout records for 'gangseo'.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
