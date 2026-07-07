"""Seed the 증빙자료 관리대장 (official sheet 15) for the demo tenant.

The standard IEQAS evidence-document list, one row per document, with a realistic
초기 status mix so the Operations 증빙자료 / History 제출자료 screens look alive.
Idempotent: re-running resets the list to this baseline for the tenant.

  docker compose ... exec backend python seeds/evidence.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models.foundation import Tenant
from models.operations import EvidenceItem

DEMO_TENANT_SLUG = "gangseo"

# (indicator, title, related_sheet, status, manager, version, last_modified)
# status: SUBMITTED | REVIEWED | DRAFTING | MISSING
ITEMS = [
    ("불법체류율", "불법체류율 산출 근거 자료", "01", "SUBMITTED", "국제처 김담당", "v3", date(2026, 6, 20)),
    ("불법체류율", "출입국 통보공문(법무부)", "01", "SUBMITTED", "국제처 김담당", "v1", date(2026, 6, 20)),
    ("등록금부담률", "등록금부담률 산출 근거 자료", "02", "SUBMITTED", "국제처 박담당", "v2", date(2026, 6, 15)),
    ("등록금부담률", "장학금 지급 근거자료", "02", "REVIEWED", "국제처 박담당", "v3", date(2026, 6, 10)),
    ("한국법령이수율", "한국법령교육 운영계획서", "03", "SUBMITTED", "국제처 박담당", "v2", date(2026, 5, 30)),
    ("한국법령이수율", "한국법령교육 결과보고서", "03", "REVIEWED", "국제처 박담당", "v1", date(2026, 6, 5)),
    ("한국법령이수율", "법령교육 출석부(이수자명단)", "04", "DRAFTING", "국제처 박담당", "v1", None),
    ("중도탈락률", "중도탈락 현황 보고서", "09", "SUBMITTED", "국제처 이담당", "v2", date(2026, 6, 18)),
    ("중도탈락률", "자퇴서·제적 처리 내역", "09", "DRAFTING", "국제처 이담당", "v1", None),
    ("중도탈락률", "중도탈락 학생명단", "10", "REVIEWED", "국제처 이담당", "v1", date(2026, 6, 12)),
    ("공인언어능력", "공인언어능력 산출 근거 자료", "11", "SUBMITTED", "국제처 이담당", "v2", date(2026, 6, 22)),
    ("공인언어능력", "TOPIK·KIIP 성적 증빙자료(학생별)", "11", "REVIEWED", "국제처 이담당", "v1", date(2026, 6, 8)),
    ("공인언어능력", "공인언어능력 학생명단", "12", "DRAFTING", "국제처 이담당", "v1", None),
    ("학업지원(정성)", "학업지원 프로그램 운영계획서", "05", "MISSING", None, None, None),
    ("학업지원(정성)", "학업지원 참여학생 명단", "06", "MISSING", None, None, None),
    ("생활·진로지원(정성)", "생활·진로지원 운영계획서", "07", "MISSING", None, None, None),
    ("생활·진로지원(정성)", "생활·진로지원 참여학생 명단", "08", "MISSING", None, None, None),
    ("만족도 및 관리(정성)", "만족도 조사 결과보고서", "13", "MISSING", "국제처 김담당", None, None),
    ("만족도 및 관리(정성)", "만족도 원자료(학생별 응답)", "14", "MISSING", None, None, None),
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
    tenant_id = await session.scalar(
        select(Tenant.id).where(Tenant.slug == DEMO_TENANT_SLUG)
    )
    if tenant_id is None:
        raise SystemExit(f"Demo tenant '{DEMO_TENANT_SLUG}' not seeded — run seeds/demo_gangseo.py first.")

    # Reset this tenant's list to the baseline (idempotent).
    await session.execute(
        delete(EvidenceItem).where(EvidenceItem.tenant_id == tenant_id)
    )
    for i, (indicator, title, sheet, status, manager, version, modified) in enumerate(ITEMS):
        session.add(
            EvidenceItem(
                tenant_id=tenant_id,
                indicator=indicator,
                title=title,
                related_sheet=sheet,
                status=status,
                manager=manager,
                version=version,
                last_modified=modified,
                sort_order=i,
            )
        )
    return len(ITEMS)


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            n = await seed(session)
            await session.commit()
        print(f"Seeded evidence_items: {n} rows for '{DEMO_TENANT_SLUG}'.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
