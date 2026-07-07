"""Evidence endpoints — 증빙자료 관리대장 (official sheet 15).

GET   /evidence          — the evidence list + status summary (Operations 증빙자료,
                           History 제출자료).
PATCH /evidence/{id}     — staff updates a document's 제출 상태 / 담당자.
"""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from database import get_db
from models.foundation import AuditLog, User
from models.operations import EvidenceItem

router = APIRouter(prefix="/evidence", tags=["evidence"])

STATUS_KR = {
    "MISSING": "미작성",
    "DRAFTING": "작성중",
    "REVIEWED": "검토완료",
    "SUBMITTED": "제출완료",
}
STATUS_TONE = {
    "MISSING": "red",
    "DRAFTING": "amber",
    "REVIEWED": "blue",
    "SUBMITTED": "green",
}
VALID_STATUS = set(STATUS_KR)


class EvidenceRow(BaseModel):
    id: str
    indicator: str
    title: str
    related_sheet: str | None
    status: str
    status_label: str
    tone: str
    manager: str
    version: str
    last_modified: str


class EvidenceSummary(BaseModel):
    total: int
    missing: int
    drafting: int
    reviewed: int
    submitted: int


class EvidenceList(BaseModel):
    items: list[EvidenceRow]
    summary: EvidenceSummary


class EvidenceUpdate(BaseModel):
    status: str | None = None
    manager: str | None = None


def _fmt(d: date | None) -> str:
    return d.strftime("%Y.%m.%d") if d else "-"


def _row(e: EvidenceItem) -> EvidenceRow:
    return EvidenceRow(
        id=str(e.id),
        indicator=e.indicator,
        title=e.title,
        related_sheet=e.related_sheet,
        status=e.status,
        status_label=STATUS_KR.get(e.status, e.status),
        tone=STATUS_TONE.get(e.status, "slate"),
        manager=e.manager or "미배정",
        version=e.version or "-",
        last_modified=_fmt(e.last_modified),
    )


@router.get("", response_model=EvidenceList)
async def list_evidence(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> EvidenceList:
    rows = (
        await session.execute(
            select(EvidenceItem)
            .where(EvidenceItem.tenant_id == tenant_id)
            .order_by(EvidenceItem.sort_order)
        )
    ).scalars().all()

    def cnt(s: str) -> int:
        return sum(1 for e in rows if e.status == s)

    return EvidenceList(
        items=[_row(e) for e in rows],
        summary=EvidenceSummary(
            total=len(rows),
            missing=cnt("MISSING"),
            drafting=cnt("DRAFTING"),
            reviewed=cnt("REVIEWED"),
            submitted=cnt("SUBMITTED"),
        ),
    )


@router.patch("/{item_id}", response_model=EvidenceRow)
async def update_evidence(
    item_id: str,
    body: EvidenceUpdate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> EvidenceRow:
    try:
        uid = uuid.UUID(item_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="evidence item not found")

    e = await session.scalar(
        select(EvidenceItem).where(
            EvidenceItem.tenant_id == tenant_id, EvidenceItem.id == uid
        )
    )
    if e is None:
        raise HTTPException(status_code=404, detail="evidence item not found")

    changed: list[str] = []
    if body.status is not None:
        if body.status not in VALID_STATUS:
            raise HTTPException(
                status_code=422,
                detail=f"invalid status (allowed: {', '.join(sorted(VALID_STATUS))})",
            )
        e.status = body.status
        e.last_modified = date.today()
        changed.append("status")
    if body.manager is not None:
        e.manager = body.manager
        changed.append("manager")

    if changed:
        session.add(
            AuditLog(
                tenant_id=tenant_id,
                actor_user_id=user.id,
                action="EVIDENCE_UPDATE",
                target_type="evidence_items",
                target_id=str(e.id),
                meta={
                    "title": e.title,
                    "status": e.status,
                    "status_label": STATUS_KR.get(e.status, e.status),
                    "changed": changed,
                },
            )
        )

    await session.flush()
    return _row(e)
