"""Certification-history logs — 보완요청 + 조치내역.

GET/POST /history/requests  — 교육부 보완요청 사항.
GET/POST /history/actions   — 조치내역 타임라인 (append-only).
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from database import get_db
from models.foundation import User
from models.operations import ActionRecord, SupplementRequest

router = APIRouter(prefix="/history", tags=["history"])


def _fmt(d: date | None) -> str:
    return d.strftime("%Y.%m.%d") if d else "-"


# ── 보완요청 ────────────────────────────────────────────────────────────────
SUPP_KR = {"PENDING": "대기", "IN_PROGRESS": "처리 중", "DONE": "처리 완료"}
SUPP_TONE = {"PENDING": "slate", "IN_PROGRESS": "amber", "DONE": "green"}
SUPP_STATUSES = set(SUPP_KR)


class RequestRow(BaseModel):
    id: str
    date: str
    content: str
    indicator: str
    deadline: str
    status: str
    status_label: str
    tone: str


class RequestCreate(BaseModel):
    content: str = Field(min_length=1)
    indicator: str | None = None
    deadline: date | None = None
    received_date: date | None = None
    status: str = "PENDING"


def _request_row(r: SupplementRequest) -> RequestRow:
    return RequestRow(
        id=str(r.id),
        date=_fmt(r.received_date),
        content=r.content,
        indicator=r.indicator or "-",
        deadline=_fmt(r.deadline),
        status=r.status,
        status_label=SUPP_KR.get(r.status, r.status),
        tone=SUPP_TONE.get(r.status, "slate"),
    )


@router.get("/requests", response_model=list[RequestRow])
async def list_requests(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[RequestRow]:
    rows = (
        await session.execute(
            select(SupplementRequest)
            .where(SupplementRequest.tenant_id == tenant_id)
            .order_by(SupplementRequest.received_date.desc())
        )
    ).scalars().all()
    return [_request_row(r) for r in rows]


@router.post("/requests", response_model=RequestRow, status_code=201)
async def create_request(
    body: RequestCreate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> RequestRow:
    if body.status not in SUPP_STATUSES:
        raise HTTPException(status_code=422, detail="invalid status")
    r = SupplementRequest(
        tenant_id=tenant_id,
        received_date=body.received_date or date.today(),
        content=body.content,
        indicator=(body.indicator or None),
        deadline=body.deadline,
        status=body.status,
    )
    session.add(r)
    await session.flush()
    return _request_row(r)


# ── 조치내역 ────────────────────────────────────────────────────────────────
ACTION_COLOR = {
    "SUBMISSION": "var(--green)",
    "ALERT": "var(--amber)",
    "INFO": "var(--blue)",
}
ACTION_KINDS = set(ACTION_COLOR)


class ActionRow(BaseModel):
    id: str
    title: str
    meta: str
    color: str


class ActionCreate(BaseModel):
    title: str = Field(min_length=1)
    actor: str | None = None
    action_date: date | None = None
    kind: str = "INFO"


def _action_row(a: ActionRecord) -> ActionRow:
    return ActionRow(
        id=str(a.id),
        title=a.title,
        meta=f"{_fmt(a.action_date)} · {a.actor or '—'}",
        color=ACTION_COLOR.get(a.kind, "var(--slate-400)"),
    )


@router.get("/actions", response_model=list[ActionRow])
async def list_actions(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[ActionRow]:
    rows = (
        await session.execute(
            select(ActionRecord)
            .where(ActionRecord.tenant_id == tenant_id)
            .order_by(ActionRecord.action_date.desc())
        )
    ).scalars().all()
    return [_action_row(a) for a in rows]


@router.post("/actions", response_model=ActionRow, status_code=201)
async def create_action(
    body: ActionCreate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> ActionRow:
    if body.kind not in ACTION_KINDS:
        raise HTTPException(status_code=422, detail="invalid kind")
    a = ActionRecord(
        tenant_id=tenant_id,
        title=body.title,
        action_date=body.action_date or date.today(),
        actor=(body.actor or None),
        kind=body.kind,
    )
    session.add(a)
    await session.flush()
    return _action_row(a)
