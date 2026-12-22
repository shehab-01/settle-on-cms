"""Admin/ops endpoints: recalc-all and the protected data reset (WO §7 위험 구역, WO-13).

POST /admin/recalc-all          — recalculate every indicator
GET  /admin/reset/preview       — rows a reset would delete, and the backups (school admin)
POST /admin/reset               — {password, confirm: "초기화"}: backup, delete, audit (school admin)
GET  /admin/backups             — the school's reset backups (school admin)
GET  /admin/backups/{id}        — download one (.json.gz; audited)
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from api.deps import get_current_tenant_id, require_active, require_tenant_admin
from api.security import verify_password
from api.services import tenant_reset
from api.services.summary import certification_summary, recalc_all
from database import get_db
from models import AuditLog, Tenant, TenantBackup
from models.foundation import User

router = APIRouter(prefix="/admin", tags=["admin"])

from api.config import tenant_eval_year
from api.services.ieqas_recalc import recalculate_quietly


@router.post("/recalc-all")
async def post_recalc_all(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
):
    eval_year = await tenant_eval_year(session, tenant_id)
    ran = await recalc_all(
        session, tenant_id=tenant_id, eval_year=eval_year, actor_user_id=user.id
    )
    summary = await certification_summary(session, tenant_id=tenant_id, eval_year=eval_year)
    return {"recalculated": ran, "summary": summary, "ieqas": await recalculate_quietly(session, tenant_id)}


class ResetBody(BaseModel):
    password: str = Field(min_length=1, max_length=200)
    confirm: str = Field(max_length=20)


CONFIRM_WORD = "초기화"


@router.get("/reset/preview")
async def reset_preview(session: AsyncSession = Depends(get_db), user: User = Depends(require_tenant_admin)) -> dict:
    """What a reset would delete (rows per table) and the backups already taken."""
    tenant = await session.get(Tenant, user.tenant_id)
    return {"counts": await tenant_reset.counts(session, tenant), "backups": await _backups(session, tenant.id)}


@router.post("/reset")
async def post_reset(body: ResetBody, session: AsyncSession = Depends(get_db),
                     user: User = Depends(require_tenant_admin)) -> dict:
    """데이터 초기화: the admin's password again (재인증) and the word 초기화, then an automatic backup, the
    deletion and an audit log (kept: audit logs are never deleted). Settings, users and rules stay.
    """
    if not verify_password(user.password_hash, body.password):
        raise HTTPException(403, "비밀번호가 맞지 않습니다.")
    if body.confirm.strip() != CONFIRM_WORD:
        raise HTTPException(400, f"확인 문구 '{CONFIRM_WORD}'를 입력하세요.")
    tenant = await session.get(Tenant, user.tenant_id)
    deleted, backup = await tenant_reset.reset(session, tenant, user.id)
    session.add(AuditLog(
        tenant_id=tenant.id, actor_user_id=user.id, action="TENANT_DATA_RESET", target_type="tenant",
        target_id=str(tenant.id),
        meta={"summary": f"데이터 초기화: {sum(deleted.values())}건 삭제 (백업 {backup.id})",
              "before": {"rows": deleted}, "after": {"rows": {k: 0 for k in deleted}},
              "backup_id": str(backup.id), "backup_sha256": backup.sha256},
    ))
    await session.flush()
    ieqas = await recalculate_quietly(session, tenant.id)
    return {"reset": True, "deleted": deleted, "backup": tenant_reset.backup_out(backup), "ieqas": ieqas}


async def _backups(session: AsyncSession, tenant_id) -> list[dict]:
    rows = (await session.scalars(select(TenantBackup).where(TenantBackup.tenant_id == tenant_id)
                                  .order_by(TenantBackup.created_at.desc()))).all()
    return [tenant_reset.backup_out(b) for b in rows]


@router.get("/backups")
async def list_backups(session: AsyncSession = Depends(get_db), user: User = Depends(require_tenant_admin)) -> list:
    return await _backups(session, user.tenant_id)


@router.get("/backups/{backup_id}")
async def download_backup(backup_id: str, session: AsyncSession = Depends(get_db),
                          user: User = Depends(require_tenant_admin)) -> Response:
    """The backup file (.json.gz). It holds students' personal data, so each download is audited."""
    try:
        bid = uuid.UUID(backup_id)
    except ValueError as exc:
        raise HTTPException(404, "백업을 찾을 수 없습니다") from exc
    b = await session.scalar(select(TenantBackup).options(undefer(TenantBackup.content)).where(
        TenantBackup.id == bid, TenantBackup.tenant_id == user.tenant_id))
    if b is None:
        raise HTTPException(404, "백업을 찾을 수 없습니다")
    session.add(AuditLog(tenant_id=user.tenant_id, actor_user_id=user.id, action="TENANT_BACKUP_DOWNLOAD",
                         target_type="tenant_backup", target_id=str(b.id),
                         meta={"summary": f"초기화 백업 내려받기 ({b.created_at:%Y-%m-%d %H:%M})", "before": None,
                               "after": {"backup_id": str(b.id), "size_bytes": b.size_bytes}}))
    await session.flush()
    name = f"settleon-backup-{b.created_at:%Y%m%d-%H%M%S}.json.gz"
    return Response(b.content, media_type="application/gzip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
