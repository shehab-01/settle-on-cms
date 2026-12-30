"""Student endpoints.

GET /students/list        — StudentListRow[] for the 전체 학생 명단 screen.
GET /students/{id}/risk   — StudentRisk (score + contributing reasons) for the
                            risk-score modal.

Real fields + deterministic risk (see api/services/risk.py). lastCounsel from
counseling_records; lastLogin "–" (not tracked in Phase 1-A).
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import tenant_eval_year
from api.deps import get_current_tenant_id, require_active
from api.services import ieqas_vocab as vocab
from api.services.ieqas_recalc import recalculate_quietly
from api.services.ieqas_undo import revive_claims
from api.services.risk import compute_risk_map
from api.services.rule_engine import resolve_threshold
from database import get_db
from models.domain import (
    AttendanceRecord,
    CounselingRecord,
    DropoutRecord,
    IllegalStayConfirmation,
    LawEducationCompletion,
    Student,
    TopikScore,
    TuitionRecord,
    VisaRecord,
)
from models.foundation import AuditLog, Tenant, User

router = APIRouter(prefix="/students", tags=["students"])

NO_COUNSEL = "상담 이력 없음"
NO_LOGIN = "–"


class StudentListRow(BaseModel):
    id: str
    name: str
    nation: str
    dept: str
    prof: str
    staff: str
    lastCounsel: str
    lastLogin: str
    score: int
    riskTone: str


class RiskReason(BaseModel):
    label: str
    color: str


class StudentRisk(BaseModel):
    id: str
    name: str
    score: int
    reasons: list[RiskReason]


def _fmt(d: date) -> str:
    return d.strftime("%Y.%m.%d")


# NOTE: literal "/list" is declared before any "/{id}" route, so it never gets
# captured as a path parameter.
@router.get("/list", response_model=list[StudentListRow])
async def get_students_list(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[StudentListRow]:
    students = (
        await session.execute(
            select(Student).where(Student.tenant_id == tenant_id).order_by(Student.student_no)
        )
    ).scalars().all()

    last_counsel = {
        r[0]: r[1]
        for r in (
            await session.execute(
                select(CounselingRecord.student_no, func.max(CounselingRecord.counsel_date))
                .where(CounselingRecord.tenant_id == tenant_id)
                .group_by(CounselingRecord.student_no)
            )
        ).all()
    }

    risk = await compute_risk_map(session, tenant_id=tenant_id, eval_year=await tenant_eval_year(session, tenant_id))

    rows: list[StudentListRow] = []
    for s in students:
        r = risk.get(s.student_no)
        lc = last_counsel.get(s.student_no)
        rows.append(
            StudentListRow(
                id=s.student_no,
                name=s.name,
                nation=s.nationality or "",
                dept=s.department or "",
                prof=s.advisor_professor or "",
                staff=s.staff_manager or "",
                lastCounsel=_fmt(lc) if lc else NO_COUNSEL,
                lastLogin=NO_LOGIN,
                score=r.score if r else 0,
                riskTone=r.tone if r else "low",
            )
        )
    return rows


class StudentSearchHit(BaseModel):
    id: str
    name: str
    nation: str
    visa: str
    score: int


# NOTE: declared before "/{student_no}" routes so it isn't captured as a path param.
@router.get("/search", response_model=list[StudentSearchHit])
async def search_students(
    q: str = "",
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[StudentSearchHit]:
    """Global search — match by 이름 / 학번 / 국적 (used by the header search)."""
    query = q.strip()
    if not query:
        return []
    like = f"%{query}%"
    students = (
        await session.execute(
            select(Student)
            .where(
                Student.tenant_id == tenant_id,
                or_(
                    Student.name.ilike(like),
                    Student.student_no.ilike(like),
                    Student.nationality.ilike(like),
                ),
            )
            .order_by(Student.student_no)
            .limit(8)
        )
    ).scalars().all()
    risk = await compute_risk_map(session, tenant_id=tenant_id, eval_year=await tenant_eval_year(session, tenant_id))
    return [
        StudentSearchHit(
            id=s.student_no,
            name=s.name,
            nation=s.nationality or "",
            visa=s.visa_type or "",
            score=(risk.get(s.student_no).score if risk.get(s.student_no) else 0),
        )
        for s in students
    ]


class RiskStudent(BaseModel):
    id: str
    name: str
    nation: str
    score: int
    reasons: list[RiskReason]


@router.get("/risk/top5", response_model=list[RiskStudent])
async def get_risk_top5(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[RiskStudent]:
    """오늘의 위험학생 TOP 5 — students with the highest live risk score."""
    students = (
        await session.execute(
            select(Student).where(Student.tenant_id == tenant_id)
        )
    ).scalars().all()
    risk = await compute_risk_map(session, tenant_id=tenant_id, eval_year=await tenant_eval_year(session, tenant_id))

    scored = []
    for s in students:
        r = risk.get(s.student_no)
        if r and r.score > 0:
            scored.append(
                (
                    r.score,
                    RiskStudent(
                        id=s.student_no,
                        name=s.name,
                        nation=s.nationality or "",
                        score=r.score,
                        reasons=[RiskReason(**x) for x in r.reasons],
                    ),
                )
            )
    scored.sort(key=lambda t: t[0], reverse=True)
    return [row for _, row in scored[:5]]


@router.get("/{student_no}/risk", response_model=StudentRisk)
async def get_student_risk(
    student_no: str,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> StudentRisk:
    student = await session.scalar(
        select(Student).where(
            Student.tenant_id == tenant_id, Student.student_no == student_no
        )
    )
    if student is None:
        raise HTTPException(status_code=404, detail=f"student {student_no} not found")

    risk = await compute_risk_map(session, tenant_id=tenant_id, eval_year=await tenant_eval_year(session, tenant_id))
    r = risk.get(student_no)
    return StudentRisk(
        id=student_no,
        name=student.name,
        score=r.score if r else 0,
        reasons=[RiskReason(**x) for x in (r.reasons if r else [])],
    )


# --- Student profile drawer (8 tabs) ---------------------------------------- #

LANGUAGE = "LANGUAGE"


class KV(BaseModel):
    d: str
    e: str


class DocRow(BaseModel):
    n: str
    s: str


class AlertRow(BaseModel):
    d: str
    t: str


class StudentProfile(BaseModel):
    id: str
    name: str
    nation: str
    dept: str
    prof: str
    staff: str
    score: int
    visa: str
    visaExp: str
    visaHistory: list[KV]
    counsel: list[KV]
    riskTrend: list[int]
    topikGrade: str
    topikReq: str
    topikDate: str
    laweduStatus: str
    laweduDate: str
    docs: list[DocRow]
    alerts: list[AlertRow]


@router.get("/{student_no}", response_model=StudentProfile)
async def get_student_profile(
    student_no: str,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> StudentProfile:
    student = await session.scalar(
        select(Student).where(
            Student.tenant_id == tenant_id, Student.student_no == student_no
        )
    )
    if student is None:
        raise HTTPException(status_code=404, detail=f"student {student_no} not found")

    visa = await session.scalar(
        select(VisaRecord).where(
            VisaRecord.tenant_id == tenant_id, VisaRecord.student_no == student_no
        )
    )
    topik = await session.scalar(
        select(TopikScore).where(
            TopikScore.tenant_id == tenant_id, TopikScore.student_no == student_no
        )
    )
    lawedu = await session.scalar(
        select(LawEducationCompletion).where(
            LawEducationCompletion.tenant_id == tenant_id,
            LawEducationCompletion.student_no == student_no,
        )
    )
    counsel_rows = (
        await session.execute(
            select(CounselingRecord)
            .where(
                CounselingRecord.tenant_id == tenant_id,
                CounselingRecord.student_no == student_no,
            )
            .order_by(CounselingRecord.counsel_date.desc())
        )
    ).scalars().all()

    risk = await compute_risk_map(session, tenant_id=tenant_id, eval_year=await tenant_eval_year(session, tenant_id))
    r = risk.get(student_no)
    score = r.score if r else 0

    # visa
    visa_type = (visa.visa_type if visa else None) or student.visa_type or "-"
    visa_exp = _fmt(visa.expiry_date) if visa else "-"
    visa_history: list[KV] = []
    if visa is not None:
        if visa.issue_date:
            visa_history.append(KV(d=_fmt(visa.issue_date), e=f"{visa_type} 발급"))
        visa_history.append(KV(d=_fmt(visa.expiry_date), e="체류만료 예정"))

    # counsel
    counsel = [
        KV(d=_fmt(c.counsel_date), e=(c.memo or c.counsel_type or "상담"))
        for c in counsel_rows
    ]

    # topik: current grade + required grade for this applicant type
    if topik is None:
        topik_grade = "-"
    elif topik.competency_type == "TOPIK":
        topik_grade = f"TOPIK {topik.topik_level}급" if topik.topik_level else "-"
    else:
        topik_grade = f"{topik.competency_type} {topik.recognized_level or ''}".strip()
    topik_date = _fmt(topik.test_date) if topik and topik.test_date else "-"
    topik_req = "-"
    if topik is not None:
        tenant = await session.get(Tenant, tenant_id)
        if tenant is not None:
            row = await resolve_threshold(
                session,
                code=LANGUAGE,
                cert=tenant.certification_status,
                school=tenant.school_type,
                count=tenant.enrollment_count,
                eval_year=await tenant_eval_year(session, tenant_id),
                applicant_type=topik.applicant_type,
            )
            if row is not None and row.required_grade:
                lvl = row.required_grade.split("_")[-1]
                topik_req = f"TOPIK {lvl}급"

    # law education
    lawedu_status = "이수완료" if (lawedu and lawedu.completed) else "미이수"
    lawedu_date = _fmt(lawedu.education_date) if lawedu and lawedu.education_date else "-"

    return StudentProfile(
        id=student.student_no,
        name=student.name,
        nation=student.nationality or "",
        dept=student.department or "",
        prof=student.advisor_professor or "-",
        staff=student.staff_manager or "-",
        score=score,
        visa=visa_type,
        visaExp=visa_exp,
        visaHistory=visa_history,
        counsel=counsel,
        # 6-month risk-score history is not tracked in Phase 1-A; show the current
        # score as a single point rather than fabricating a trend.
        riskTrend=[score],
        topikGrade=topik_grade,
        topikReq=topik_req,
        topikDate=topik_date,
        laweduStatus=lawedu_status,
        laweduDate=lawedu_date,
        docs=[],    # no documents table in Phase 1-A
        alerts=[],  # no alerts sent yet (SMS/email deferred)
    )


# --- Student detail page + single-student CRUD (P1) ------------------------- #

DEGREES = set(vocab.DEGREE_PROGRAM)
STATUSES = set(vocab.ACADEMIC_STATUS)


class StudentBasic(BaseModel):
    id: str
    name: str
    name_en: str | None = None
    nationality: str | None = None
    nationality_code: str | None = None
    department: str | None = None
    major: str | None = None
    grade_year: int | None = None
    degree_program: str | None = None
    academic_status: str = "ENROLLED"
    status_changed_on: date | None = None  # 학적변동일
    admission_ym: str | None = None
    visa_type: str | None = None
    advisor_professor: str | None = None
    staff_manager: str | None = None
    email: str | None = None
    phone: str | None = None
    note: str | None = None


class StudentSaved(StudentBasic):
    recalc: str  # "ok", or why the indicators could not be recalculated


def _basic(s: Student) -> StudentBasic:
    return StudentBasic(
        id=s.student_no, name=s.name, name_en=s.name_en, nationality=s.nationality,
        nationality_code=s.nationality_code, department=s.department, major=s.major,
        grade_year=s.grade_year, degree_program=s.degree_program,
        academic_status=s.academic_status, status_changed_on=s.status_changed_on, admission_ym=s.admission_ym,
        visa_type=s.visa_type, advisor_professor=s.advisor_professor,
        staff_manager=s.staff_manager, email=s.email, phone=s.phone, note=s.note,
    )


def _d(x) -> str:
    return x.strftime("%Y.%m.%d") if x else "-"


def _numf(x):
    return float(x) if x is not None else None


async def _rows(session, model, tenant_id, student_no, order):
    return (
        await session.execute(
            select(model)
            .where(model.tenant_id == tenant_id, model.student_no == student_no)
            .order_by(order)
        )
    ).scalars().all()


@router.get("/{student_no}/detail")
async def get_student_detail(
    student_no: str,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    s = await session.scalar(
        select(Student).where(
            Student.tenant_id == tenant_id, Student.student_no == student_no
        )
    )
    if s is None:
        raise HTTPException(status_code=404, detail=f"student {student_no} not found")

    risk = await compute_risk_map(session, tenant_id=tenant_id, eval_year=await tenant_eval_year(session, tenant_id))
    r = risk.get(student_no)

    visa = await _rows(session, VisaRecord, tenant_id, student_no, VisaRecord.expiry_date.desc())
    illegal = await _rows(session, IllegalStayConfirmation, tenant_id, student_no, IllegalStayConfirmation.confirmed_date.desc())
    dropout = await _rows(session, DropoutRecord, tenant_id, student_no, DropoutRecord.dropout_date.desc())
    tuition = await _rows(session, TuitionRecord, tenant_id, student_no, TuitionRecord.semester.desc())
    lawedu = await _rows(session, LawEducationCompletion, tenant_id, student_no, LawEducationCompletion.education_date.desc())
    topik = await _rows(session, TopikScore, tenant_id, student_no, TopikScore.test_date.desc())
    attend = await _rows(session, AttendanceRecord, tenant_id, student_no, AttendanceRecord.semester.desc())
    counsel = await _rows(session, CounselingRecord, tenant_id, student_no, CounselingRecord.counsel_date.desc())

    return {
        "basic": _basic(s).model_dump(),
        "score": r.score if r else 0,
        "riskReasons": (r.reasons if r else []),
        "visa": [
            {
                "id": str(v.id), "visa_type": v.visa_type or "-",
                "expiry_date": _d(v.expiry_date), "issue_date": _d(v.issue_date),
                "extension_status": v.extension_status,
                "extension_apply_date": _d(v.extension_apply_date),
                "appointment_at": _d(v.appointment_at),
                "appointment_reason": v.appointment_reason or "-",
                "appointment_org": v.appointment_org or "-",
            }
            for v in visa
        ],
        "illegal_stay": [
            {"id": str(i.id), "confirmed": i.confirmed, "notified": i.notified, "confirmed_date": _d(i.confirmed_date), "reason": i.reason or "-", "source": i.source or "-"}
            for i in illegal
        ],
        "dropout": [
            {"id": str(dr.id), "dropout_date": _d(dr.dropout_date), "dropout_type": dr.dropout_type or "-", "reason": dr.reason or "-"}
            for dr in dropout
        ],
        "tuition": [
            {"id": str(t.id), "registered": t.registered, "tuition_paid": _numf(t.tuition_paid), "scholarship": _numf(t.scholarship), "semester": t.semester or "-"}
            for t in tuition
        ],
        "law_education": [
            {"id": str(le.id), "completed": le.completed, "session_no": le.session_no or "-", "education_date": _d(le.education_date), "education_hours": le.education_hours}
            for le in lawedu
        ],
        "topik": [
            {"id": str(tp.id), "applicant_type": tp.applicant_type, "competency_type": tp.competency_type, "topik_level": tp.topik_level, "recognized_level": tp.recognized_level or "-", "test_date": _d(tp.test_date), "test_type": tp.test_type or "-"}
            for tp in topik
        ],
        "attendance": [
            {"id": str(a.id), "attendance_rate": _numf(a.attendance_rate), "semester": a.semester or "-"}
            for a in attend
        ],
        "counsel": [
            {"id": str(c.id), "counsel_date": _d(c.counsel_date), "counsel_type": c.counsel_type or "일반 상담", "counselor": c.counselor or "미배정", "memo": c.memo or ""}
            for c in counsel
        ],
    }


class StudentUpdate(BaseModel):
    name: str | None = None
    name_en: str | None = None
    nationality: str | None = None
    nationality_code: str | None = None
    department: str | None = None
    major: str | None = None
    grade_year: int | None = None
    degree_program: str | None = None
    academic_status: str | None = None
    status_changed_on: date | None = None
    admission_ym: str | None = None
    visa_type: str | None = None
    advisor_professor: str | None = None
    staff_manager: str | None = None
    email: str | None = None
    phone: str | None = None
    note: str | None = None


def _validate_enums(degree_program, academic_status):
    if degree_program and degree_program not in DEGREES:
        raise HTTPException(status_code=422, detail=f"invalid degree_program (allowed: {', '.join(sorted(DEGREES))})")
    if academic_status and academic_status not in STATUSES:
        raise HTTPException(status_code=422, detail=f"invalid academic_status (allowed: {', '.join(sorted(STATUSES))})")


def _check_status_date(academic_status: str, status_changed_on: date | None) -> None:
    """The same rule as form (1)."""
    if academic_status != "ENROLLED" and status_changed_on is None:
        raise HTTPException(status_code=422, detail="재학이 아닌 학생은 학적변동일이 필요합니다")


async def _saved(session: AsyncSession, tenant_id, s: Student) -> StudentSaved:
    basic = _basic(s)
    result = await recalculate_quietly(session, tenant_id)  # failures are logged, never raised
    return StudentSaved(**basic.model_dump(), recalc="ok" if result["ok"] else result["error"])


@router.post("", response_model=StudentSaved, status_code=201)
async def create_student(
    body: StudentBasic,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> StudentSaved:
    sno = body.id.strip()
    if not sno:
        raise HTTPException(status_code=422, detail="학번(student_no)은 필수입니다.")
    _validate_enums(body.degree_program, body.academic_status)
    _check_status_date(body.academic_status or "ENROLLED", body.status_changed_on)
    exists = await session.scalar(
        select(Student.id).where(Student.tenant_id == tenant_id, Student.student_no == sno)
    )
    if exists is not None:
        raise HTTPException(status_code=409, detail=f"학번 {sno} 는 이미 존재합니다.")

    s = Student(
        tenant_id=tenant_id, student_no=sno, name=body.name, name_en=body.name_en,
        nationality=body.nationality, nationality_code=body.nationality_code,
        department=body.department, major=body.major, grade_year=body.grade_year,
        degree_program=body.degree_program, academic_status=body.academic_status or "ENROLLED",
        status_changed_on=body.status_changed_on, admission_ym=body.admission_ym, visa_type=body.visa_type,
        advisor_professor=body.advisor_professor, staff_manager=body.staff_manager,
        email=body.email, phone=body.phone, note=body.note,
    )
    session.add(s)
    await session.flush()
    await revive_claims(session, await session.get(Tenant, tenant_id))
    session.add(AuditLog(
        tenant_id=tenant_id, actor_user_id=user.id, action="STUDENT_CREATE",
        target_type="students", target_id=sno, meta={"student_no": sno, "name": s.name},
    ))
    return await _saved(session, tenant_id, s)


@router.patch("/{student_no}", response_model=StudentSaved)
async def update_student(
    student_no: str,
    body: StudentUpdate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> StudentSaved:
    s = await session.scalar(
        select(Student).where(Student.tenant_id == tenant_id, Student.student_no == student_no)
    )
    if s is None:
        raise HTTPException(status_code=404, detail=f"student {student_no} not found")
    _validate_enums(body.degree_program, body.academic_status)
    old = (s.academic_status, s.status_changed_on)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(s, field, value)
    if (s.academic_status, s.status_changed_on) != old:  # a date that was already blank does not stop other edits
        _check_status_date(s.academic_status, s.status_changed_on)
    await session.flush()
    session.add(AuditLog(
        tenant_id=tenant_id, actor_user_id=user.id, action="STUDENT_UPDATE",
        target_type="students", target_id=student_no, meta={"student_no": student_no, "name": s.name},
    ))
    return await _saved(session, tenant_id, s)
