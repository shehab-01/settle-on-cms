"""Notification bell — derived live from existing data (no table).

Actionable alerts assembled from: 체류만료 임박(visa_records), 고위험 학생(risk engine),
불법체류율 근접관리 + 공인언어능력 미충족(indicator_results). Empty tenant → no alerts.
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.services.risk import compute_risk_map
from api.services.summary import certification_summary
from database import get_db
from models.domain import VisaRecord

router = APIRouter(prefix="/notifications", tags=["notifications"])

from api.config import tenant_eval_year
VISA_WINDOW_DAYS = 90
WARNING = "var(--c-warning)"
WATCH = "var(--c-watch)"


class Notification(BaseModel):
    id: str
    text: str
    time: str
    dot: str
    href: str


@router.get("", response_model=list[Notification])
async def list_notifications(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[Notification]:
    today = date.today()
    notes: list[Notification] = []

    visa_soon = int(
        await session.scalar(
            select(func.count())
            .select_from(VisaRecord)
            .where(
                VisaRecord.tenant_id == tenant_id,
                VisaRecord.expiry_date >= today,
                VisaRecord.expiry_date <= today + timedelta(days=VISA_WINDOW_DAYS),
            )
        )
        or 0
    )
    if visa_soon:
        notes.append(
            Notification(
                id="visa",
                text=f"체류만료 임박 {visa_soon}명 ({VISA_WINDOW_DAYS}일 이내)",
                time="실시간",
                dot=WARNING,
                href="/dashboard/visa/expire",
            )
        )

    eval_year = await tenant_eval_year(session, tenant_id)
    risk = await compute_risk_map(session, tenant_id=tenant_id, eval_year=eval_year)
    high = sum(1 for r in risk.values() if r.tone == "high")
    if high:
        notes.append(
            Notification(
                id="risk",
                text=f"고위험 학생 {high}명",
                time="실시간",
                dot=WARNING,
                href="/dashboard/students",
            )
        )

    summary = await certification_summary(session, tenant_id=tenant_id, eval_year=eval_year)
    illegal = summary["mandatory"]["illegal_stay"]
    if illegal and illegal.get("risk_status") and illegal["risk_status"] != "NORMAL":
        notes.append(
            Notification(
                id="illegal",
                text="불법체류율 근접관리 대상",
                time="실시간",
                dot=WARNING,
                href="/dashboard/illegal-stay",
            )
        )

    lang = summary["core"]["language"]
    if (lang["new"] or lang["enrolled"]) and not lang["passed"]:
        notes.append(
            Notification(
                id="lang",
                text="공인언어능력 미충족 관리 필요",
                time="실시간",
                dot=WATCH,
                href="/dashboard/language/list",
            )
        )

    return notes
