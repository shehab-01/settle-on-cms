"""Law-education endpoints.

GET /law-education/list — 명단 조회: the full roster with each student's 한국법령
                          이수 여부 (completed flag). Students with no completion
                          record are treated as not-completed (미이수).
"""

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from database import get_db
from models.domain import LawEducationCompletion, Student

router = APIRouter(prefix="/law-education", tags=["law-education"])


class LaweduRow(BaseModel):
    id: str
    name: str
    nation: str
    completed: bool
    noticeDate: str


def _fmt(d: date | None) -> str:
    return d.strftime("%Y.%m.%d") if d else "-"


@router.get("/list", response_model=list[LaweduRow])
async def get_lawedu_list(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[LaweduRow]:
    stmt = (
        select(Student, LawEducationCompletion)
        .outerjoin(
            LawEducationCompletion,
            and_(
                LawEducationCompletion.tenant_id == Student.tenant_id,
                LawEducationCompletion.student_no == Student.student_no,
            ),
        )
        .where(Student.tenant_id == tenant_id)
        .order_by(Student.student_no)
    )
    rows: list[LaweduRow] = []
    for student, rec in (await session.execute(stmt)).all():
        completed = bool(rec.completed) if rec is not None else False
        rows.append(
            LaweduRow(
                id=student.student_no,
                name=student.name,
                nation=student.nationality or "",
                completed=completed,
                noticeDate=_fmt(rec.education_date if rec is not None else None),
            )
        )
    return rows
