"""Home dashboard.

GET  /home/summary  — readiness score (0–100 from the 5 indicator margins — see
                      api/services/home.py for the rubric), 4-tier status, the
                      오늘 해야 할 일 counts, and the 다음 조치 list. Pure
                      read-model; recalc happens on upload commit, not here.
GET  /home/timeline — 업무 타임라인, rolling window merging derived dates
                      (law sessions, appointments, visa changes, 보완요청
                      deadlines, expiry clusters), the GLOBAL annual IEQAS
                      compliance milestones, and user-entered to-dos.
GET  /home/calendar — same 3-layer merge over an arbitrary [from, to] range
                      (a month), including completed to-dos; powers /calendar.
POST/PATCH/DELETE /home/events — shared-office to-do CRUD (date + done).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import tenant_eval_year
from api.deps import get_current_tenant_id, require_active
from database import get_db
from models.foundation import User
from models.operations import TenantEvent

from api.services.home import (
    TIMELINE_DEFAULT_DAYS,
    home_calendar,
    home_summary,
    home_timeline,
)

router = APIRouter(prefix="/home", tags=["home"])


class ReadinessBar(BaseModel):
    key: str
    name: str
    score: int | None
    max: int
    pct: int
    value_label: str | None
    passed: bool | None
    has_data: bool


class NextAction(BaseModel):
    label: str
    cta: str
    href: str


class TodoCounts(BaseModel):
    visa: int | None
    lang: int | None
    lawedu: int | None
    docs: int | None


class HomeSummary(BaseModel):
    eval_year: int
    certified: bool
    score: int | None
    capped: bool
    status: str  # stable | watch | warning | risk
    status_label: str
    data_complete: bool
    data_count: int
    bars: list[ReadinessBar]
    next_actions: list[NextAction]
    todos: TodoCounts


@router.get("/summary", response_model=HomeSummary)
async def get_home_summary(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> HomeSummary:
    eval_year = await tenant_eval_year(session, tenant_id)
    data = await home_summary(session, tenant_id=tenant_id, eval_year=eval_year)
    return HomeSummary(**data)


class TimelineItem(BaseModel):
    id: str | None  # set only for custom (editable/deletable) to-dos
    date: str  # ISO yyyy-mm-dd
    label: str
    type: str  # derived | compliance | custom
    href: str | None
    done: bool = False
    note: str | None = None


@router.get("/timeline", response_model=list[TimelineItem])
async def get_home_timeline(
    days: int = Query(default=TIMELINE_DEFAULT_DAYS, ge=1, le=90),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[TimelineItem]:
    items = await home_timeline(session, tenant_id=tenant_id, days=days)
    return [TimelineItem(**i) for i in items]


@router.get("/calendar", response_model=list[TimelineItem])
async def get_calendar(
    date_from: date = Query(alias="from"),
    date_to: date = Query(alias="to"),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[TimelineItem]:
    if date_to < date_from:
        raise HTTPException(status_code=400, detail="'to' must be on or after 'from'")
    if (date_to - date_from).days > 92:
        raise HTTPException(status_code=400, detail="range too wide (max ~3 months)")
    items = await home_calendar(
        session, tenant_id=tenant_id, start=date_from, end=date_to
    )
    return [TimelineItem(**i) for i in items]


def _event_item(e: TenantEvent) -> TimelineItem:
    return TimelineItem(
        id=str(e.id),
        date=e.event_date.isoformat(),
        label=e.title,
        type="custom",
        href=e.href,
        done=e.done,
        note=e.note,
    )


async def _get_event(session, tenant_id, event_id: str) -> TenantEvent:
    try:
        eid = uuid.UUID(event_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="event not found")
    event = (
        await session.execute(
            select(TenantEvent).where(
                TenantEvent.id == eid, TenantEvent.tenant_id == tenant_id
            )
        )
    ).scalar_one_or_none()
    if event is None:
        raise HTTPException(status_code=404, detail="event not found")
    return event


class EventCreate(BaseModel):
    event_date: date
    title: str = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=500)
    href: str | None = Field(default=None, max_length=200)


@router.post("/events", response_model=TimelineItem, status_code=201)
async def create_event(
    body: EventCreate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> TimelineItem:
    event = TenantEvent(
        tenant_id=tenant_id,
        event_date=body.event_date,
        title=body.title.strip(),
        note=body.note,
        href=body.href,
        created_by=user.id,
    )
    session.add(event)
    await session.flush()
    return _event_item(event)


class EventUpdate(BaseModel):
    event_date: date | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=500)
    done: bool | None = None


@router.patch("/events/{event_id}", response_model=TimelineItem)
async def update_event(
    event_id: str,
    body: EventUpdate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> TimelineItem:
    event = await _get_event(session, tenant_id, event_id)
    fields = body.model_dump(exclude_unset=True)
    if "event_date" in fields:
        event.event_date = fields["event_date"]
    if "title" in fields:
        event.title = fields["title"].strip()
    if "note" in fields:
        event.note = fields["note"]
    if "done" in fields:
        event.done = fields["done"]
        event.done_at = datetime.now(timezone.utc) if fields["done"] else None
    await session.flush()
    return _event_item(event)


@router.delete("/events/{event_id}", status_code=204)
async def delete_event(
    event_id: str,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> None:
    event = await _get_event(session, tenant_id, event_id)
    await session.delete(event)
