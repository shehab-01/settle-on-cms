"""Seed demo 민원 이력 / 보완요청 / 조치내역 for the demo tenant.

Idempotent: re-running resets these three lists to the baseline. Tenant-config
data (not uploaded data), so reset() doesn't touch them.

  docker compose ... exec backend python seeds/operational_logs.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models.foundation import Tenant
from models.operations import ActionRecord, Complaint, SupplementRequest

DEMO_TENANT_SLUG = "gangseo"

# (student_no, complaint_type, content, status, received_date)
COMPLAINTS = [
    ("20260007", "장학금 관련 문의", "성적장학금 지급 기준 문의", "RESOLVED", date(2026, 6, 12)),
    ("20260002", "비자 서류 발급 지연", "재학증명서 영문본 발급 지연 민원", "IN_PROGRESS", date(2026, 6, 22)),
    ("20260004", "기숙사 배정", "기숙사 재배정 요청", "RECEIVED", date(2026, 6, 28)),
]

# (received_date, content, indicator, deadline, status)
REQUESTS = [
    (date(2026, 6, 5), "불법체류율 산정 근거자료 세부내역 보완 요청", "불법체류율", date(2026, 7, 5), "IN_PROGRESS"),
    (date(2026, 5, 20), "공인언어능력 신입생 명단 증빙 추가 제출", "공인언어능력", date(2026, 6, 10), "DONE"),
]

# (title, action_date, actor, kind)
ACTIONS = [
    ("공인언어능력 보완자료 제출 완료", date(2026, 6, 10), "국제처 이담당", "SUBMISSION"),
    ("불법체류율 근접관리 알림 발송", date(2026, 6, 25), "시스템 자동발송", "ALERT"),
    ("2026년 1차 모니터링 데이터 제출 시작", date(2026, 4, 1), "국제처 김담당", "INFO"),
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


async def seed(session) -> tuple[int, int, int]:
    tenant_id = await session.scalar(
        select(Tenant.id).where(Tenant.slug == DEMO_TENANT_SLUG)
    )
    if tenant_id is None:
        raise SystemExit(f"Demo tenant '{DEMO_TENANT_SLUG}' not seeded — run seeds/demo_gangseo.py first.")

    for model in (Complaint, SupplementRequest, ActionRecord):
        await session.execute(delete(model).where(model.tenant_id == tenant_id))

    for sno, ctype, content, status, rdate in COMPLAINTS:
        session.add(
            Complaint(
                tenant_id=tenant_id, student_no=sno, complaint_type=ctype,
                content=content, status=status, received_date=rdate,
            )
        )
    for rdate, content, indicator, deadline, status in REQUESTS:
        session.add(
            SupplementRequest(
                tenant_id=tenant_id, received_date=rdate, content=content,
                indicator=indicator, deadline=deadline, status=status,
            )
        )
    for title, adate, actor, kind in ACTIONS:
        session.add(
            ActionRecord(
                tenant_id=tenant_id, title=title, action_date=adate, actor=actor, kind=kind,
            )
        )
    return len(COMPLAINTS), len(REQUESTS), len(ACTIONS)


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            c, r, a = await seed(session)
            await session.commit()
        print(f"Seeded operational logs for '{DEMO_TENANT_SLUG}': {c} complaints, {r} requests, {a} actions.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
