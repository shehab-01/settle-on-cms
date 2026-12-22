"""Nationality endpoints. Counts are 재적 students (재학·휴학), like the 비자 summary and the 국적별 알림
(decision #127).

GET /nation/list — 명단 조회: the full student roster with nationality, department
                   and academic status (mapped to the Korean labels the UI uses); the page
                   shows 재적 students first and can show everyone.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id
from database import get_db
from api.services import ieqas_lists
from ieqas.domain import Indicator
from models.domain import Student
from models.foundation import Tenant

router = APIRouter(prefix="/nation", tags=["nationality"])

STATUS_KR = {
    "ENROLLED": "재학",
    "LEAVE": "휴학",
    "GRADUATED": "졸업",
    "EXPELLED": "제적",
    "WITHDRAWN": "자퇴",
    "COMPLETED": "수료",
}


class NationListRow(BaseModel):
    id: str
    name: str
    nation: str
    dept: str
    status: str  # 재학 | 휴학 | 졸업 | 제적 | 자퇴 | 수료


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
    """국적별 분포 — 재적 students (재학·휴학) grouped by nationality, with % share."""
    counts = await ieqas_lists.current_by_nation(session, tenant_id)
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
    """국적 × 불법체류/중도탈락/언어 교차표 from the v2.3 calculation (decisions #126, #127). Per nationality:
    인원 = 재적 students (재학·휴학); 불법체류율 = form (5) students ÷ 인원 (the indicator's 재적 denominator);
    중도탈락률 = the dropout roster recount (자퇴·제적 in the window ÷ 재적 on the basis date); 언어능력충족 =
    counted ÷ 소명 후 population over the 언어 신입·재학 rows. "-" when a rate has no denominator. A nationality
    with no 재적 student is still listed when it has a dropout, 불법체류 or 언어 case."""
    snap = await ieqas_lists.snapshot(session, await session.get(Tenant, tenant_id))
    students = snap.data.students
    current = set((await session.execute(select(Student.student_no).where(
        Student.tenant_id == tenant_id, Student.academic_status.in_(ieqas_lists.CURRENT)))).scalars())
    illegal = {i.student_no for i in snap.data.illegal}
    population, dropped = ieqas_lists.dropout_roster(snap)

    def nation(no: str) -> str:
        s = students.get(no)
        return (s.nationality if s else "") or "미지정"

    agg: dict[str, dict[str, int]] = {}

    def add(no: str, key: str) -> None:
        a = agg.setdefault(nation(no), dict.fromkeys(("n", "illegal", "pop", "dropped", "lang_in", "lang_ok"), 0))
        a[key] += 1

    for no in students:
        if no in current:
            add(no, "n")
        if no in illegal:
            add(no, "illegal")
    for s in population:
        add(s.student_no, "pop")
    for s in dropped:
        add(s.student_no, "dropped")
    for indicator in (Indicator.LANG_NEW, Indicator.LANG_ENROLLED):
        outcome = snap.calc.outcomes.get(indicator)
        for r in (outcome.rows if outcome is not None else []):
            if r.in_after:
                add(r.student_no, "lang_in")
                if r.counted_after:
                    add(r.student_no, "lang_ok")

    def _pct(x: int, n: int) -> str:
        return f"{round(x / n * 100, 1)}%" if n else "-"

    ordered = sorted(agg.items(), key=lambda kv: (-kv[1]["n"], -kv[1]["pop"], kv[0]))
    return [
        NationAnalysisRow(
            nation=nat,
            count=f"{a['n']}명",
            illegal=_pct(a["illegal"], a["n"]),
            dropout=_pct(a["dropped"], a["pop"]),
            lang=_pct(a["lang_ok"], a["lang_in"]),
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
