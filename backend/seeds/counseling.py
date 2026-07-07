"""Seed demo 상담 이력 (counseling_records) for the Operations 상담 이력 screen.

counseling_records has a composite FK to students(tenant_id, student_no), so it
binds to whatever students already exist for the demo tenant — the demo_gangseo
seed students OR an uploaded sample roster, whichever is present. Records cycle
across the available students (so some students get multiple entries), which
means it works no matter which upload path you used.

Idempotent: re-running resets this tenant's counseling list to the baseline.
Note: POST /admin/reset wipes students and CASCADE-deletes counseling_records, so
re-run this after each reset+upload cycle.

  docker compose ... exec backend python seeds/counseling.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models.domain import CounselingRecord, Student
from models.foundation import Tenant

DEMO_TENANT_SLUG = "gangseo"

# (counsel_type, memo) — assigned across whatever students exist, newest first.
TEMPLATES = [
    ("학적 상담", "1학기 학점 이수 현황 점검"),
    ("비자 상담", "체류자격 변경(D-2→D-10) 문의"),
    ("생활 상담", "기숙사 및 아르바이트 규정 안내"),
    ("학적 상담", "휴학 사유 확인 및 복학 일정 안내"),
    ("진로 상담", "졸업 후 취업비자 전환 상담"),
    ("비자 상담", "체류기간 연장 서류 준비 안내"),
    ("학업 상담", "공인언어능력(TOPIK) 응시 계획 수립"),
    ("생활 상담", "건강보험 가입 안내"),
]
COUNSELORS = ["국제처 김담당", "국제처 이담당", "국제처 박담당", "국제처 최담당"]
BASE_DATE = date(2026, 6, 20)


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
    tenant_id = await session.scalar(
        select(Tenant.id).where(Tenant.slug == DEMO_TENANT_SLUG)
    )
    if tenant_id is None:
        raise SystemExit(
            f"Demo tenant '{DEMO_TENANT_SLUG}' not seeded — run seeds/demo_gangseo.py first."
        )

    roster = (
        await session.execute(
            select(Student.student_no)
            .where(Student.tenant_id == tenant_id)
            .order_by(Student.student_no)
        )
    ).scalars().all()
    if not roster:
        raise SystemExit(
            "No students for the demo tenant — run seeds/demo_gangseo.py or upload "
            "the student-info sample first."
        )

    # Reset this tenant's counseling list to the baseline (idempotent).
    await session.execute(
        delete(CounselingRecord).where(CounselingRecord.tenant_id == tenant_id)
    )

    added = 0
    for i, (ctype, memo) in enumerate(TEMPLATES):
        student_no = roster[i % len(roster)]
        session.add(
            CounselingRecord(
                tenant_id=tenant_id,
                student_no=student_no,
                counsel_date=BASE_DATE - timedelta(days=i * 4),
                counsel_type=ctype,
                memo=memo,
                counselor=COUNSELORS[i % len(COUNSELORS)],
            )
        )
        added += 1
    return added, 0


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            added, skipped = await seed(session)
            await session.commit()
        print(f"Seeded counseling_records: {added} rows for '{DEMO_TENANT_SLUG}' (skipped {skipped}).")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
