"""Language (TOPIK) endpoints.

GET /language/list — 명단 조회: every TOPIK record joined to its student, with the
                     required grade for that applicant type (from the LANGUAGE
                     thresholds) and a `below` flag (current < required).
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from api.services.rule_engine import resolve_threshold
from database import get_db
from models.domain import Student, TopikScore
from models.foundation import Tenant

router = APIRouter(prefix="/language", tags=["language"])

LANGUAGE = "LANGUAGE"
from api.config import DEFAULT_EVAL_YEAR


class LangRow(BaseModel):
    id: str
    name: str
    type: str          # 신입생 | 재학생
    isNew: bool
    current: str       # e.g. "TOPIK 3급"
    required: str      # e.g. "TOPIK 4급"
    below: bool        # current grade below required


async def _required_levels(session: AsyncSession, tenant: Tenant) -> dict[str, int]:
    """Required TOPIK level per applicant_type, from LANGUAGE thresholds."""
    out: dict[str, int] = {}
    eval_year = DEFAULT_EVAL_YEAR if tenant.eval_year is None else int(tenant.eval_year)
    for at in ("NEW", "ENROLLED"):
        row = await resolve_threshold(
            session,
            code=LANGUAGE,
            cert=tenant.certification_status,
            school=tenant.school_type,
            count=tenant.enrollment_count,
            eval_year=eval_year,
            applicant_type=at,
        )
        if row is not None and row.required_grade:
            try:
                out[at] = int(row.required_grade.split("_")[1])
            except (IndexError, ValueError):
                pass
    return out


@router.get("/list", response_model=list[LangRow])
async def get_language_list(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[LangRow]:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        return []
    req = await _required_levels(session, tenant)

    stmt = (
        select(Student, TopikScore)
        .join(
            TopikScore,
            and_(
                TopikScore.tenant_id == Student.tenant_id,
                TopikScore.student_no == Student.student_no,
            ),
        )
        .where(Student.tenant_id == tenant_id)
        .order_by(Student.student_no)
    )
    rows: list[LangRow] = []
    for student, t in (await session.execute(stmt)).all():
        is_new = t.applicant_type == "NEW"
        req_level = req.get(t.applicant_type)
        if t.competency_type == "TOPIK":
            level = t.topik_level
            current = f"TOPIK {level}급" if level else "TOPIK -"
            below = bool(level is not None and req_level is not None and level < req_level)
        else:
            # accepted alternative (KIIP/세종/TOEFL/자체) — qualifies as meeting
            current = f"{t.competency_type} {t.recognized_level or ''}".strip()
            below = False
        required = f"TOPIK {req_level}급" if req_level else "-"
        rows.append(
            LangRow(
                id=student.student_no,
                name=student.name,
                type="신입생" if is_new else "재학생",
                isNew=is_new,
                current=current,
                required=required,
                below=below,
            )
        )
    return rows
