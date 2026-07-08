"""Seed the GLOBAL annual IEQAS compliance milestones (홈 업무 타임라인 layer 2).

Dates anchored to the 편람 evaluation cycle; MOE 공고-specific dates (제출 마감
등) are editable data rows — adjust here or directly in the table when the
yearly 공고 lands. Idempotent (upsert on month/day/label/effective_year).

  docker compose ... exec backend python seeds/compliance_milestones.py
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models.operations import ComplianceMilestone

EFFECTIVE_YEAR = 2025

# (month, day, label, href, note)
MILESTONES = [
    (2, 28, "중도탈락률 산정기간 종료", "/dashboard/dropout/list",
     "편람 산식: 직전년도 3.1 ~ 평가연도 2.28"),
    (4, 1, "재적 외국인유학생 산정 기준일", "/dashboard/students",
     "모든 비율 지표의 분모 기준일 (4.1 재적)"),
    (6, 30, "불법체류율 산정기간 종료", "/dashboard/illegal-stay",
     "법무부 기준: 직전년도 7.1 ~ 평가연도 6.30"),
    (7, 31, "인증 모니터링 자료 제출", "/dashboard/indicators",
     "MOE 공고에 따라 일자 조정 — 데이터 행 수정으로 반영"),
    (12, 15, "법령교육 연 1회 이수 요건 점검", "/dashboard/law-education/list",
     "연 1회(1시간 이상, 필수주제 포함) 요건 연말 점검"),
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


async def seed(session) -> int:
    for month, day, label, href, note in MILESTONES:
        await session.execute(
            pg_insert(ComplianceMilestone)
            .values(
                month=month,
                day=day,
                label=label,
                href=href,
                note=note,
                effective_year=EFFECTIVE_YEAR,
            )
            .on_conflict_do_update(
                constraint="uq_compliance_milestones",
                set_={"href": href, "note": note},
            )
        )
    return int(
        await session.scalar(select(func.count()).select_from(ComplianceMilestone))
        or 0
    )


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        total = await seed(session)
        await session.commit()
    await engine.dispose()
    print(f"compliance_milestones seeded — {total} rows total")


if __name__ == "__main__":
    asyncio.run(main())
