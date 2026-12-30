"""데이터 초기화 (WO §7 설정 하단 위험 구역, WO-13): automatic backup, then delete the school's data.

What a reset deletes (``RESET_TABLES``): the uploaded forms and everything entered or computed from them —
students and their rows, 법령교육 운영, 내국인 집계, 소명 and 증빙 files, 공시 values, imports and their 증빙,
대학 검토 값, 보완 입력 records, upload batches and what an undo would put back, and the results. Only the current 평가연도: a table with ``eval_year`` keeps its other years
(비자, 비자 변경 and 상담 records have no year and are all deleted).

What it keeps: 대학 기준 설정 (the tenant row), users, rules and school overrides, 학과 → 계열, saved column
mappings, the 운영센터 records (증빙자료 관리대장, 민원, 조치, 보완요청, 일정), the data and results of
other years (인증이력, e.g. imported history), the 보고서 that were made and the ticks set for them, 정성 실적 자료, the copies made when a year was closed (``year_closings``) and every
audit log.

Before deleting, every row it is about to delete is written to ``tenant_backups`` as gzip JSON in the same
transaction, so the backup exists exactly when the reset happened.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Table, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import eval_year_for
from api.services.years import is_chosen
from database import Base
from models import Tenant, TenantBackup

# Children before parents (students last but one: the form rows reference it; results last).
RESET_TABLES = (
    "attendance_records",
    "counseling_records",
    "dropout_records",
    "illegal_stay_confirmations",
    "language_scores",
    "law_education_completions",
    "topik_scores",
    "tuition_records",
    "visa_change_requests",
    "visa_records",
    "students",
    "law_education_sessions",
    "domestic_tuition_inputs",
    "exemption_records",
    "claim_evidence_files",
    "disclosure_evidence_files",
    "disclosure_values",
    "disclosure_imports",
    "ieqas_review_values",
    "supplement_inputs",
    "upload_undos",
    "upload_batches",
    "verdict_results",
    "indicator_results",
)

# 정성 실적 자료: a reset leaves it, as it is written by hand; it goes with a 초안 that is deleted.
WRITTEN_TABLES = ("qualitative_texts", "qualitative_files", "qualitative_images")

BACKUP_FORMAT = "settleon-tenant-backup/1"


def _table(name: str) -> Table:
    return Base.metadata.tables[name]


def _tables(session: AsyncSession, also: tuple[str, ...] = ()) -> list[str]:
    """A past year's reset leaves what is not kept by year (비자, 상담): it belongs to the school's current work."""
    return [n for n in (*RESET_TABLES, *also) if not is_chosen(session) or "eval_year" in _table(n).c]


def _where(table: Table, tenant: Tenant) -> list:
    clauses = [table.c.tenant_id == tenant.id]
    if "eval_year" in table.c:
        clauses.append(table.c.eval_year == eval_year_for(tenant))
    return clauses


def _plain(value):
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, bytes | bytearray | memoryview):
        return {"$base64": base64.b64encode(bytes(value)).decode("ascii")}
    return value


async def counts(session: AsyncSession, tenant: Tenant) -> dict[str, int]:
    """Rows a reset would delete, per table (shown before confirming and kept in the audit log)."""
    out = {}
    for name in _tables(session):
        table = _table(name)
        out[name] = await session.scalar(select(func.count()).select_from(table).where(*_where(table, tenant))) or 0
    return out


async def dump(session: AsyncSession, tenant: Tenant, names, *, without: tuple[str, ...] = ()) -> dict[str, list[dict]]:
    """The school's rows of the 평가연도 being worked on, as JSON values, leaving out the columns ``without``."""
    tables: dict[str, list[dict]] = {}
    for name in names:
        table = _table(name)
        columns = [c for c in table.c if c.name not in without]
        rows = (await session.execute(select(*columns).where(*_where(table, tenant)))).mappings().all()
        tables[name] = [{k: _plain(v) for k, v in row.items()} for row in rows]
    return tables


async def backup(session: AsyncSession, tenant: Tenant, user_id, reason: str = "reset",
                 also: tuple[str, ...] = ()) -> TenantBackup:
    """Snapshot every row a reset deletes (gzip JSON, bytes as base64)."""
    tables = await dump(session, tenant, _tables(session, also))
    doc = {"format": BACKUP_FORMAT, "tenant": {"id": str(tenant.id), "slug": tenant.slug, "name": tenant.name},
           "eval_year": eval_year_for(tenant), "created_at": datetime.utcnow().isoformat() + "Z", "reason": reason,
           "tables": tables}
    content = gzip.compress(json.dumps(doc, ensure_ascii=False).encode("utf-8"))
    b = TenantBackup(tenant_id=tenant.id, reason=reason, table_counts={k: len(v) for k, v in tables.items()},
                     size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), content=content,
                     created_by=user_id)
    session.add(b)
    await session.flush()
    return b


async def clear(session: AsyncSession, tenant: Tenant, also: tuple[str, ...] = ()) -> dict[str, int]:
    """Delete the reset's rows (no backup, audit logs kept). Returns the rows deleted per table."""
    deleted = {}
    for name in _tables(session, also):
        table = _table(name)
        deleted[name] = (await session.execute(delete(table).where(*_where(table, tenant)))).rowcount or 0
    await session.flush()
    return deleted


async def reset(session: AsyncSession, tenant: Tenant, user_id, reason: str = "reset",
                also: tuple[str, ...] = ()) -> tuple[dict[str, int], TenantBackup]:
    """Back up, then delete; ``also``: more tables. Both happen in the caller's transaction."""
    b = await backup(session, tenant, user_id, reason, also)
    return await clear(session, tenant, also), b


def backup_out(b: TenantBackup) -> dict:
    return {"id": str(b.id), "reason": b.reason, "created_at": b.created_at.isoformat() if b.created_at else None,
            "size_bytes": b.size_bytes, "sha256": b.sha256, "table_counts": b.table_counts,
            "rows": sum((b.table_counts or {}).values())}
