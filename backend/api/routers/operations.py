"""Operations-center endpoints — 상담 이력 + 감사로그.

GET /operations/counsel   — 학생 상담 이력 (counseling_records + 학생명).
GET /operations/audit     — 감사로그 (audit_logs, INSERT-only, 수정·삭제 불가).

Both read live from the DB. audit_logs is populated at runtime (엑셀 업로드 →
UPLOAD_COMMIT, 지표 재계산 → RECALC_*); counseling_records is demo-seeded via
seeds/counseling.py (and would be written by the counseling UI in a later slice).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from api.timefmt import kst_text
from database import get_db
from models.domain import CounselingRecord, Student
from models.foundation import AuditLog, User
from models.operations import Complaint

router = APIRouter(prefix="/operations", tags=["operations"])

# ── 감사로그 행위(action) → 한국어 라벨 ──────────────────────────────────────
ACTION_KR = {
    "UPLOAD_COMMIT": "엑셀 업로드",
    "RECALC_ILLEGAL_STAY": "불법체류율 재계산",
    "RECALC_DROPOUT": "중도탈락률 재계산",
    "RECALC_LAW_EDUCATION": "한국법령이수율 재계산",
    "RECALC_TUITION": "등록금부담률 재계산",
    "RECALC_LANGUAGE": "공인언어능력 재계산",
    "TENANT_CONFIG_UPDATE": "대학 기준 설정 변경",
    "TENANT_DATA_RESET": "데이터 초기화",
    "TENANT_BACKUP_DOWNLOAD": "초기화 백업 내려받기",
    "IEQAS_CLAIMS_UPDATE": "소명 입력",
    "IEQAS_EVIDENCE_CREATE": "소명 증빙 첨부",
    "IEQAS_EVIDENCE_DELETE": "소명 증빙 삭제",
    "IEQAS_DISCLOSURE_IMPORT": "공시 파일 가져오기",
    "IEQAS_DISCLOSURE_UPDATE": "공시값 입력",
    "IEQAS_DISCLOSURE_REASON": "공시 불일치 사유",
    "IEQAS_DISCLOSURE_EVIDENCE_CREATE": "공시 불일치 증빙 첨부",
    "IEQAS_DISCLOSURE_EVIDENCE_DELETE": "공시 불일치 증빙 삭제",
    "IEQAS_DOMESTIC_UPDATE": "내국인 집계 (양식 10) 변경",
    "IEQAS_DEPT_MAP_UPDATE": "학과→계열 매핑 변경",
    "IEQAS_SCHOOL_NAMES_UPDATE": "공시 학교명 변경",
    "IEQAS_SUPPLEMENT": "보완 입력",
    "IEQAS_REVIEW_VALUE": "대학 검토 값 입력",
    "IEQAS_FORM_CHECK": "서식 검증",
    "IEQAS_TEMPLATE_CHECK": "서식 자동값 대조",
    "COUNSEL_CREATE": "상담 이력 등록",
    "EVIDENCE_UPDATE": "증빙자료 상태 변경",
    "HISTORY_IMPORT": "지표 이력 가져오기",
    "STUDENT_CREATE": "학생 등록",
    "STUDENT_UPDATE": "학생 정보 수정",
    "STUDENT_RECORD_UPDATE": "학생 자료 입력/수정",
    "STUDENT_RECORD_DELETE": "학생 자료 삭제",
    "VISA_CHANGE_CREATE": "비자 변경 등록",
    "VISA_CHANGE_UPDATE": "비자 변경 수정",
    "VISA_CHANGE_DELETE": "비자 변경 삭제",
}

# meta.template (spec.code) → 한국어 자료명 (감사로그 대상 표기용)
TEMPLATE_KR = {
    "STUDENT_INFO": "학생기본정보",
    "ILLEGAL_STAY": "불법체류 확정현황",
    "VISA": "비자정보",
    "DROPOUT": "중도탈락현황",
    "LAW_EDUCATION": "한국법령교육 이수현황",
    "LAW_SESSION": "한국법령교육 운영현황",
    "TUITION": "등록금 납부현황",
    "TOPIK": "공인언어능력",
    "ATTENDANCE": "출결현황",
}


def _fmt_date(d: date | None) -> str:
    return d.strftime("%Y.%m.%d") if d else "-"


def _fmt_dt(d: datetime | None) -> str:
    return kst_text(d)  # WO-U3: Korean time


# ── 상담 이력 ────────────────────────────────────────────────────────────────
class CounselRow(BaseModel):
    id: str
    date: str
    student_no: str
    name: str
    type: str
    counselor: str
    memo: str


@router.get("/counsel", response_model=list[CounselRow])
async def list_counsel(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[CounselRow]:
    rows = (
        await session.execute(
            select(CounselingRecord, Student.name)
            .join(
                Student,
                (Student.tenant_id == CounselingRecord.tenant_id)
                & (Student.student_no == CounselingRecord.student_no),
                isouter=True,
            )
            .where(CounselingRecord.tenant_id == tenant_id)
            .order_by(CounselingRecord.counsel_date.desc())
        )
    ).all()

    return [
        CounselRow(
            id=str(c.id),
            date=_fmt_date(c.counsel_date),
            student_no=c.student_no,
            name=name or "-",
            type=c.counsel_type or "일반 상담",
            counselor=c.counselor or "미배정",
            memo=c.memo or "",
        )
        for c, name in rows
    ]


class CounselCreate(BaseModel):
    student_no: str = Field(min_length=1)
    counsel_date: date | None = None          # 미지정 시 오늘
    counsel_type: str | None = None
    memo: str | None = None
    counselor: str | None = None


@router.post("/counsel", response_model=CounselRow, status_code=201)
async def create_counsel(
    body: CounselCreate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> CounselRow:
    # 학번은 해당 테넌트 재적생이어야 함 (counseling_records → students 복합 FK).
    student = await session.scalar(
        select(Student).where(
            Student.tenant_id == tenant_id, Student.student_no == body.student_no
        )
    )
    if student is None:
        raise HTTPException(status_code=404, detail=f"학번 {body.student_no} 학생을 찾을 수 없습니다.")

    rec = CounselingRecord(
        tenant_id=tenant_id,
        student_no=body.student_no,
        counsel_date=body.counsel_date or date.today(),
        counsel_type=(body.counsel_type or None),
        memo=(body.memo or None),
        counselor=(body.counselor or None),
    )
    session.add(rec)
    await session.flush()

    session.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_user_id=user.id,
            action="COUNSEL_CREATE",
            target_type="counseling_records",
            target_id=str(rec.id),
            meta={
                "student_no": rec.student_no,
                "student_name": student.name,
                "counsel_type": rec.counsel_type or "일반 상담",
            },
        )
    )

    return CounselRow(
        id=str(rec.id),
        date=_fmt_date(rec.counsel_date),
        student_no=rec.student_no,
        name=student.name,
        type=rec.counsel_type or "일반 상담",
        counselor=rec.counselor or "미배정",
        memo=rec.memo or "",
    )


# ── 감사로그 ────────────────────────────────────────────────────────────────
class AuditRow(BaseModel):
    id: str
    datetime: str
    actor: str
    action: str
    code: str  # the stored action, e.g. IEQAS_CLAIMS_UPDATE
    target: str
    # WO-14: 변경 전·후 값, as stored in meta (None when the entry has none)
    before: Any = None
    after: Any = None


def _audit_target(a: AuditLog) -> str:
    meta = a.meta or {}
    if a.action == "UPLOAD_COMMIT":
        tpl = TEMPLATE_KR.get(meta.get("template", ""), meta.get("template", "자료"))
        success = meta.get("success")
        total = meta.get("total")
        if success is not None and total is not None:
            return f"{tpl} {success}/{total}건"
        return tpl
    if a.action.startswith("RECALC_"):
        ind = meta.get("indicator")
        val = meta.get("calculated_value")
        if ind and val is not None:
            return f"{ind} = {val}"
        return ind or "지표 결과"
    if a.action == "COUNSEL_CREATE":
        nm, sno = meta.get("student_name"), meta.get("student_no")
        who = f"{nm}({sno})" if nm and sno else (sno or "학생")
        ctype = meta.get("counsel_type")
        return f"{who} · {ctype}" if ctype else who
    if a.action == "EVIDENCE_UPDATE":
        title = meta.get("title", "증빙자료")
        label = meta.get("status_label")
        return f"{title} → {label}" if label else title
    if a.action in ("STUDENT_CREATE", "STUDENT_UPDATE"):
        nm, sno = meta.get("name"), meta.get("student_no")
        return f"{nm}({sno})" if nm and sno else (sno or "학생")
    if a.action in ("STUDENT_RECORD_UPDATE", "STUDENT_RECORD_DELETE"):
        sno, domain = meta.get("student_no"), meta.get("domain")
        return f"{sno} · {domain}" if sno and domain else (sno or "학생 자료")
    if a.action.startswith("VISA_CHANGE_"):
        sno = meta.get("student_no", "학생")
        frm, to = meta.get("from_visa"), meta.get("to_visa")
        return f"{sno} · {frm or '?'}→{to}" if to else sno
    if a.action == "HISTORY_IMPORT":
        return f"과거연도 {meta.get('imported', '')}건"
    if meta.get("summary"):  # IEQAS v2.3 and reset entries carry their own one-line summary
        return str(meta["summary"])
    if a.target_type and a.target_id:
        return f"{a.target_type} · {a.target_id}"
    return a.target_type or "-"


@router.get("/audit", response_model=list[AuditRow])
async def list_audit(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    limit: int = 200,
) -> list[AuditRow]:
    rows = (
        await session.execute(
            select(AuditLog, User.name)
            .join(User, User.id == AuditLog.actor_user_id, isouter=True)
            .where(AuditLog.tenant_id == tenant_id)
            .order_by(AuditLog.created_at.desc())
            .limit(min(max(limit, 1), 500))
        )
    ).all()

    return [
        AuditRow(
            id=str(a.id),
            datetime=_fmt_dt(a.created_at),
            actor=actor or "시스템",
            action=ACTION_KR.get(a.action, a.action),
            code=a.action,
            target=_audit_target(a),
            before=(a.meta or {}).get("before"),
            after=(a.meta or {}).get("after"),
        )
        for a, actor in rows
    ]


# ── 민원 이력 ────────────────────────────────────────────────────────────────
COMPLAINT_KR = {"RECEIVED": "접수", "IN_PROGRESS": "처리중", "RESOLVED": "처리완료"}
COMPLAINT_TONE = {"RECEIVED": "slate", "IN_PROGRESS": "amber", "RESOLVED": "green"}
COMPLAINT_STATUSES = set(COMPLAINT_KR)


class ComplaintRow(BaseModel):
    id: str
    date: str
    student_no: str
    type: str
    status: str
    status_label: str
    tone: str


class ComplaintCreate(BaseModel):
    complaint_type: str = Field(min_length=1)
    student_no: str | None = None
    content: str | None = None
    received_date: date | None = None
    status: str = "RECEIVED"


def _complaint_row(c: Complaint) -> ComplaintRow:
    return ComplaintRow(
        id=str(c.id),
        date=_fmt_date(c.received_date),
        student_no=c.student_no or "-",
        type=c.complaint_type,
        status=c.status,
        status_label=COMPLAINT_KR.get(c.status, c.status),
        tone=COMPLAINT_TONE.get(c.status, "slate"),
    )


@router.get("/complaints", response_model=list[ComplaintRow])
async def list_complaints(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[ComplaintRow]:
    rows = (
        await session.execute(
            select(Complaint)
            .where(Complaint.tenant_id == tenant_id)
            .order_by(Complaint.received_date.desc())
        )
    ).scalars().all()
    return [_complaint_row(c) for c in rows]


@router.post("/complaints", response_model=ComplaintRow, status_code=201)
async def create_complaint(
    body: ComplaintCreate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
) -> ComplaintRow:
    if body.status not in COMPLAINT_STATUSES:
        raise HTTPException(status_code=422, detail="invalid status")
    c = Complaint(
        tenant_id=tenant_id,
        student_no=(body.student_no or None),
        complaint_type=body.complaint_type,
        content=(body.content or None),
        status=body.status,
        received_date=body.received_date or date.today(),
    )
    session.add(c)
    await session.flush()
    return _complaint_row(c)
