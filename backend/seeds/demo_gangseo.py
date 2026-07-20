"""Demo data seed — Gangseo University (강서대학교).

Creates the single Phase 1-A tenant plus a small, realistic set of confirmed
overstay students so the recalc can produce a real verdict before the Excel
upload pipeline exists.

Baseline (confirmed with product owner): 4-year, CERTIFIED, metro (Seoul),
enrollment 250. With 5 confirmed overstays -> 5/250 = 2.00% vs the certified
150-1000 threshold (< 2%) -> FAIL -> CERTIFICATION_RISK.

>>> EDIT THESE if the real Gangseo baseline differs — the enrollment number
    drives the headline rate. Re-runnable (idempotent).

Run inside the backend container:
  docker compose -f docker-compose.yml -f docker-compose.local.yml \
      exec backend python seeds/demo_gangseo.py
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

from models.domain import IllegalStayConfirmation, Student
from models.foundation import Tenant

# --- Gangseo baseline --------------------------------------------------------
TENANT = dict(
    slug="gangseo",
    # settleon_key = the IEQAS token's `tkey`; deps._resolve_tenant_by_key matches
    # on it, and /auth/me returns it as tenant_slug (the URL slug). Must be set, or
    # a real token would miss this row and try to insert a duplicate `slug`.
    settleon_key="gangseo",
    name="강서대학교",
    school_type="4YEAR",
    certification_status="CERTIFIED",
    region="METRO",
    enrollment_count=250,
)

# --- 5 confirmed-overstay students (student_no keyed) ------------------------
# 20221045 ties to the home "위험학생 TOP 5" card flagged 불법체류 확정.
STUDENTS = [
    dict(student_no="20221045", name="Pham T.", nationality="베트남",
         department="호텔경영학과", degree_program="UNDERGRAD",
         advisor_professor="박서연 교수", staff_manager="국제처 김담당", visa_type="D-2"),
    dict(student_no="20219050", name="Nguyen H.", nationality="베트남",
         department="경영학과", degree_program="UNDERGRAD",
         advisor_professor="이정훈 교수", staff_manager="국제처 이담당", visa_type="D-2"),
    dict(student_no="20223012", name="Wang L.", nationality="중국",
         department="컴퓨터공학과", degree_program="UNDERGRAD",
         advisor_professor="김도윤 교수", staff_manager="국제처 박담당", visa_type="D-2"),
    dict(student_no="20218077", name="Bao C.", nationality="중국",
         department="전자공학과", degree_program="MASTERS",
         advisor_professor="최은서 교수", staff_manager="국제처 최담당", visa_type="D-2"),
    dict(student_no="20225104", name="Karimov A.", nationality="우즈베키스탄",
         department="기계공학과", degree_program="UNDERGRAD",
         advisor_professor="정민재 교수", staff_manager="국제처 이담당", visa_type="D-2"),
]

CONFIRMATIONS = [
    dict(student_no="20221045", confirmed_date=date(2026, 6, 12),
         reason="체류기간 초과", source="출입국 통보"),
    dict(student_no="20219050", confirmed_date=date(2026, 6, 20),
         reason="체류기간 초과", source="출입국 통보"),
    dict(student_no="20223012", confirmed_date=date(2026, 7, 3),
         reason="자격외 활동", source="출입국 통보"),
    dict(student_no="20218077", confirmed_date=date(2026, 7, 9),
         reason="체류기간 초과", source="자체 확인"),
    dict(student_no="20225104", confirmed_date=date(2026, 7, 15),
         reason="체류기간 초과", source="출입국 통보"),
]


def _async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit(
            "DATABASE_URL is not set. Run inside the backend container:\n"
            "  docker compose -f docker-compose.yml -f docker-compose.local.yml "
            "exec backend python seeds/demo_gangseo.py"
        )
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


async def seed(session) -> tuple[str, int, int]:
    # 1) Tenant (upsert on slug).
    t = pg_insert(Tenant).values(**TENANT)
    t = t.on_conflict_do_update(
        index_elements=[Tenant.slug],
        set_={
            "settleon_key": t.excluded.settleon_key,
            "name": t.excluded.name,
            "school_type": t.excluded.school_type,
            "certification_status": t.excluded.certification_status,
            "region": t.excluded.region,
            "enrollment_count": t.excluded.enrollment_count,
        },
    )
    await session.execute(t)
    tenant_id = await session.scalar(
        select(Tenant.id).where(Tenant.slug == TENANT["slug"])
    )

    # 2) Students (upsert on tenant_id + student_no).
    for s in STUDENTS:
        st = pg_insert(Student).values(tenant_id=tenant_id, academic_status="ENROLLED", **s)
        st = st.on_conflict_do_update(
            constraint="uq_students_tenant_no",
            set_={
                "name": st.excluded.name,
                "nationality": st.excluded.nationality,
                "department": st.excluded.department,
                "degree_program": st.excluded.degree_program,
                "advisor_professor": st.excluded.advisor_professor,
                "staff_manager": st.excluded.staff_manager,
                "visa_type": st.excluded.visa_type,
            },
        )
        await session.execute(st)

    # 3) Confirmations (upsert on tenant_id + student_no).
    for c in CONFIRMATIONS:
        cf = pg_insert(IllegalStayConfirmation).values(tenant_id=tenant_id, **c)
        cf = cf.on_conflict_do_update(
            constraint="uq_illegal_conf_tenant_student",
            set_={
                "confirmed_date": cf.excluded.confirmed_date,
                "reason": cf.excluded.reason,
                "source": cf.excluded.source,
            },
        )
        await session.execute(cf)

    return str(tenant_id), len(STUDENTS), len(CONFIRMATIONS)


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            tenant_id, n_students, n_conf = await seed(session)
            await session.commit()
        print(
            f"Seeded tenant '{TENANT['slug']}' ({TENANT['name']}) id={tenant_id}: "
            f"{n_students} students, {n_conf} illegal-stay confirmations.\n"
            f"Baseline: {TENANT['school_type']} / {TENANT['certification_status']} / "
            f"{TENANT['region']} / enrollment {TENANT['enrollment_count']}."
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
