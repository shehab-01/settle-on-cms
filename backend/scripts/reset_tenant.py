"""Dev tool — reset a school's data from the shell, the same way as 설정 > 위험 구역 (POST /admin/reset).

Saves a backup first (tenant_backups, downloadable on the settings page), then deletes the uploaded, entered and
calculated data listed in api/services/tenant_reset.RESET_TABLES. Keeps the school's settings, users, rules,
past-year results and the audit log, and records the reset in the audit log (TENANT_DATA_RESET).

  docker compose exec backend python scripts/reset_tenant.py [slug]
  (slug defaults to 'gangseo')
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select

from api.services import tenant_reset
from api.services.ieqas_recalc import recalculate_quietly
from database import AsyncSessionLocal
from models.foundation import AuditLog, Tenant

DEFAULT_SLUG = "gangseo"


async def reset(session, slug: str) -> dict:
    tenant = (await session.scalars(select(Tenant).where(Tenant.slug == slug))).first()
    if tenant is None:
        raise SystemExit(f"Tenant '{slug}' not found.")
    deleted, backup = await tenant_reset.reset(session, tenant, None)
    total = sum(deleted.values())
    session.add(AuditLog(
        tenant_id=tenant.id, actor_user_id=None, action="TENANT_DATA_RESET", target_type="tenant",
        target_id=str(tenant.id),
        meta={"summary": f"데이터 초기화 (서버 스크립트): {total}건 삭제 (백업 {backup.id})",
              "before": {"rows": deleted}, "after": {"rows": {k: 0 for k in deleted}},
              "backup_id": str(backup.id), "backup_sha256": backup.sha256},
    ))
    await recalculate_quietly(session, tenant.id)  # as the settings page does: the verdict reads 확정 불가
    return {"deleted": {k: v for k, v in deleted.items() if v}, "backup_id": str(backup.id)}


async def main() -> None:
    slug = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SLUG
    async with AsyncSessionLocal() as session:
        result = await reset(session, slug)
        await session.commit()
    print(f"Reset tenant '{slug}': {result}")


if __name__ == "__main__":
    asyncio.run(main())
