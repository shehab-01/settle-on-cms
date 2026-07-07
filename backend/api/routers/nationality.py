"""Nationality endpoints.

GET /nation/list — 명단 조회: the full student roster with nationality, department
                   and academic status (mapped to the Korean labels the UI uses).
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from database import get_db
from models.domain import (
    DropoutRecord,
    IllegalStayConfirmation,
    Student,
    TopikScore,
)

router = APIRouter(prefix="/nation", tags=["nationality"])

STATUS_KR = {
    "ENROLLED": "재학",
    "LEAVE": "휴학",
    "GRADUATED": "졸업",
    "EXPELLED": "제적",
}


class NationListRow(BaseModel):
    id: str
    name: str
    nation: str
    dept: str
    status: str  # 재학 | 휴학 | 졸업 | 제적


class NationCount(BaseModel):
    nation: str
    count: int
    pct: int


class NationSummary(BaseModel):
    total: int
    distinct_countries: int
    by_nation: list[NationCount]


@router.get("/summary", response_model=NationSummary)
async def get_nation_summary(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> NationSummary:
    """국적별 분포 — student counts grouped by nationality, with % share."""
    rows = (
        await session.execute(
            select(Student.nationality, func.count())
            .where(Student.tenant_id == tenant_id)
            .group_by(Student.nationality)
        )
    ).all()
    counts = [((nat or "미지정"), int(n)) for nat, n in rows]
    total = sum(n for _, n in counts)
    by_nation = sorted(
        (
            NationCount(
                nation=nat,
                count=n,
                pct=round(n / total * 100) if total else 0,
            )
            for nat, n in counts
        ),
        key=lambda x: x.count,
        reverse=True,
    )
    distinct = len([1 for nat, _ in counts if nat != "미지정"])
    return NationSummary(
        total=total, distinct_countries=distinct, by_nation=by_nation
    )


class NationAnalysisRow(BaseModel):
    nation: str
    count: str    # "356명"
    illegal: str  # "1.1%"
    dropout: str  # "4.8%"
    lang: str     # "52%"


@router.get("/analysis", response_model=list[NationAnalysisRow])
async def get_nation_analysis(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[NationAnalysisRow]:
    """국적 × 불법체류/중도탈락/언어 교차표 — derived from uploaded data.
    (lang% is an approximation: TOPIK 3급 이상 OR a non-TOPIK competency.)"""
    students = (
        await session.execute(
            select(Student.student_no, Student.nationality).where(
                Student.tenant_id == tenant_id
            )
        )
    ).all()
    illegal_nos = set(
        (
            await session.execute(
                select(IllegalStayConfirmation.student_no).where(
                    IllegalStayConfirmation.tenant_id == tenant_id,
                    IllegalStayConfirmation.confirmed.is_(True),
                )
            )
        ).scalars().all()
    )
    dropout_nos = set(
        (
            await session.execute(
                select(DropoutRecord.student_no).where(
                    DropoutRecord.tenant_id == tenant_id
                )
            )
        ).scalars().all()
    )
    lang_nos = set(
        (
            await session.execute(
                select(TopikScore.student_no).where(
                    TopikScore.tenant_id == tenant_id,
                    or_(TopikScore.topik_level >= 3, TopikScore.competency_type != "TOPIK"),
                )
            )
        ).scalars().all()
    )

    agg: dict[str, list[int]] = {}  # nation -> [count, illegal, dropout, lang]
    for sno, nat in students:
        a = agg.setdefault(nat or "미지정", [0, 0, 0, 0])
        a[0] += 1
        a[1] += sno in illegal_nos
        a[2] += sno in dropout_nos
        a[3] += sno in lang_nos

    def _pct(x: int, n: int) -> str:
        return f"{round(x / n * 100, 1)}%" if n else "0%"

    ordered = sorted(agg.items(), key=lambda kv: kv[1][0], reverse=True)
    return [
        NationAnalysisRow(
            nation=nat,
            count=f"{a[0]}명",
            illegal=_pct(a[1], a[0]),
            dropout=_pct(a[2], a[0]),
            lang=_pct(a[3], a[0]),
        )
        for nat, a in ordered
    ]


@router.get("/list", response_model=list[NationListRow])
async def get_nation_list(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[NationListRow]:
    students = (
        await session.execute(
            select(Student)
            .where(Student.tenant_id == tenant_id)
            .order_by(Student.student_no)
        )
    ).scalars().all()
    return [
        NationListRow(
            id=s.student_no,
            name=s.name,
            nation=s.nationality or "",
            dept=s.department or "",
            status=STATUS_KR.get(s.academic_status, s.academic_status),
        )
        for s in students
    ]
