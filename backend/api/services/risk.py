"""Deterministic student risk scoring — aggregates in-scope Phase-1A signals into
a 0-100 score + tone + reasons. NOT AI prediction (that's Phase 2); this is a
transparent, DB-driven rollup of overstay / dropout / visa-expiry / attendance /
TOPIK-gap / law-ed signals.

Computed on read (batched: one query per signal table, then in-memory scoring).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.services.rule_engine import resolve_threshold
from models.domain import (
    AttendanceRecord,
    DropoutRecord,
    IllegalStayConfirmation,
    LawEducationCompletion,
    Student,
    TopikScore,
    VisaRecord,
)
from models.foundation import Tenant
from models.risk import RiskRule

LANGUAGE = "LANGUAGE"

# reason colors (match the frontend's CSS vars)
RED = "var(--red)"
ORANGE = "var(--orange)"
AMBER = "var(--amber-ink)"

_DEFAULT_POINTS = {
    "OVERSTAY": 50, "DROPOUT": 40, "VISA_30": 25, "VISA_60": 15, "VISA_90": 8,
    "ATTENDANCE_70": 20, "ATTENDANCE_80": 10, "TOPIK_GAP": 15, "LAWEDU": 10,
}
_DEFAULT_LEVELS = {"HIGH": 70, "MID": 40}


@dataclass
class RiskResult:
    score: int
    tone: str  # high | mid | low
    reasons: list[dict] = field(default_factory=list)  # {label, color}


async def _load_rules(session: AsyncSession) -> tuple[dict, dict]:
    points = dict(_DEFAULT_POINTS)
    levels = dict(_DEFAULT_LEVELS)
    for r in (await session.execute(select(RiskRule))).scalars().all():
        (points if r.kind == "SIGNAL" else levels)[r.code] = r.value
    return points, levels


async def _required_topik(session, tenant: Tenant, eval_year: int) -> dict[str, int]:
    """Required TOPIK level per applicant_type, from LANGUAGE thresholds."""
    out: dict[str, int] = {}
    for at in ("NEW", "ENROLLED"):
        row = await resolve_threshold(
            session, code=LANGUAGE, cert=tenant.certification_status,
            school=tenant.school_type, count=tenant.enrollment_count,
            eval_year=eval_year, applicant_type=at,
        )
        if row is not None and row.required_grade:
            try:
                out[at] = int(row.required_grade.split("_")[1])
            except (IndexError, ValueError):
                pass
    return out


async def compute_risk_map(
    session: AsyncSession, *, tenant_id, eval_year: int
) -> dict[str, RiskResult]:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        return {}
    points, levels = await _load_rules(session)
    today = date.today()

    async def _scalars(stmt):
        return (await session.execute(stmt)).all()

    overstay = {
        r[0] for r in await _scalars(
            select(IllegalStayConfirmation.student_no).where(
                IllegalStayConfirmation.tenant_id == tenant_id,
                IllegalStayConfirmation.confirmed.is_(True),
            )
        )
    }
    dropout = {
        r[0] for r in await _scalars(
            select(DropoutRecord.student_no).where(DropoutRecord.tenant_id == tenant_id)
        )
    }
    visa = {
        r[0]: r[1] for r in await _scalars(
            select(VisaRecord.student_no, VisaRecord.expiry_date).where(
                VisaRecord.tenant_id == tenant_id
            )
        )
    }
    attend = {
        r[0]: r[1] for r in await _scalars(
            select(AttendanceRecord.student_no, AttendanceRecord.attendance_rate).where(
                AttendanceRecord.tenant_id == tenant_id
            )
        )
    }
    lawedu = {
        r[0]: r[1] for r in await _scalars(
            select(LawEducationCompletion.student_no, LawEducationCompletion.completed).where(
                LawEducationCompletion.tenant_id == tenant_id
            )
        )
    }
    topik = {
        r[0]: (r[1], r[2], r[3]) for r in await _scalars(
            select(
                TopikScore.student_no,
                TopikScore.topik_level,
                TopikScore.applicant_type,
                TopikScore.competency_type,
            ).where(TopikScore.tenant_id == tenant_id)
        )
    }
    req_topik = await _required_topik(session, tenant, eval_year)

    students = [
        r[0] for r in await _scalars(
            select(Student.student_no).where(Student.tenant_id == tenant_id)
        )
    ]

    result: dict[str, RiskResult] = {}
    for sno in students:
        score = 0
        reasons: list[dict] = []

        if sno in overstay:
            score += points["OVERSTAY"]
            reasons.append({"label": "불법체류 확정", "color": RED})
        if sno in dropout:
            score += points["DROPOUT"]
            reasons.append({"label": "중도탈락 기록", "color": RED})

        exp = visa.get(sno)
        if exp is not None:
            dday = (exp - today).days
            if 0 <= dday <= 30:
                score += points["VISA_30"]
                reasons.append({"label": f"체류만료 {dday}일 이내", "color": RED})
            elif dday <= 60:
                score += points["VISA_60"]
                reasons.append({"label": f"체류만료 {dday}일 이내", "color": ORANGE})
            elif dday <= 90:
                score += points["VISA_90"]
                reasons.append({"label": f"체류만료 {dday}일 이내", "color": AMBER})

        rate = attend.get(sno)
        if rate is not None:
            rate = float(rate)
            if rate < 70:
                score += points["ATTENDANCE_70"]
                reasons.append({"label": f"출석 저조 ({rate:.0f}%)", "color": RED})
            elif rate < 80:
                score += points["ATTENDANCE_80"]
                reasons.append({"label": f"출석 저조 ({rate:.0f}%)", "color": ORANGE})

        if sno in topik:
            level, at, ctype = topik[sno]
            req = req_topik.get(at)
            # only TOPIK below the required level is a gap; accepted alternatives meet.
            if ctype == "TOPIK" and level is not None and req is not None and level < req:
                score += points["TOPIK_GAP"]
                reasons.append({"label": "TOPIK 기준 미충족", "color": AMBER})

        if sno in lawedu and lawedu[sno] is False:
            score += points["LAWEDU"]
            reasons.append({"label": "한국법령교육 미이수", "color": AMBER})

        score = min(100, score)
        tone = "high" if score >= levels["HIGH"] else "mid" if score >= levels["MID"] else "low"
        result[sno] = RiskResult(score=score, tone=tone, reasons=reasons)

    return result
