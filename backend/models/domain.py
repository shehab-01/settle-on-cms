"""Domain tables — Phase 1-A.

- students: master record, keyed on (tenant_id, student_no / 학번).
- illegal_stay_confirmations: confirmed overstays (illegal-stay numerator).
- visa_records: current visa + expiry per student.
- dropout_records: dropped-out students (dropout numerator).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from database import Base
from models.mixins import CreatedAtMixin, TimestampMixin


class Student(Base, TimestampMixin):
    __tablename__ = "students"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    name_en: Mapped[str | None] = mapped_column(String(100))             # 성명(영문)
    nationality: Mapped[str | None] = mapped_column(String(50))
    nationality_code: Mapped[str | None] = mapped_column(String(3))     # 국적코드(ISO)
    birth_date: Mapped[date | None] = mapped_column(Date)
    admission_ym: Mapped[str | None] = mapped_column(String(7))
    grade_year: Mapped[int | None] = mapped_column(Integer)             # 학년
    department: Mapped[str | None] = mapped_column(String(100))
    major: Mapped[str | None] = mapped_column(String(100))
    degree_program: Mapped[str | None] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(String(300))               # 비고
    academic_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'ENROLLED'")
    )
    advisor_professor: Mapped[str | None] = mapped_column(String(100))
    staff_manager: Mapped[str | None] = mapped_column(String(100))
    visa_type: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))

    # --- IEQAS v2.3 form (1) fields (WO-02, migration 0027) --------------------
    # Codes, not labels: api/services/ieqas_vocab.py maps them to the core's values.
    # degree_program doubles as 과정구분 (program_level) and academic_status as 학적상태.
    course_type: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'degree'")
    )
    admission_kind: Mapped[str | None] = mapped_column(String(20))   # 입학구분
    entry_track: Mapped[str | None] = mapped_column(String(20))      # 입학유형
    admission_term: Mapped[str | None] = mapped_column(String(6))    # 입학학기 "2025-2"
    admission_date: Mapped[date | None] = mapped_column(Date)        # 입학일
    status_changed_on: Mapped[date | None] = mapped_column(Date)     # 학적변동일 (latest only)
    english_country: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )  # 영어권 국가 출신
    field_group: Mapped[str | None] = mapped_column(String(120))     # 계열

    __table_args__ = (
        CheckConstraint(
            "degree_program IS NULL OR degree_program IN "
            "('UNDERGRAD','ASSOCIATE','MASTERS','DOCTORAL','INTEGRATED','PRO_TECH_MASTER')",
            name="ck_students_degree",
        ),
        CheckConstraint(
            "academic_status IN "
            "('ENROLLED','LEAVE','WITHDRAWN','EXPELLED','GRADUATED','COMPLETED')",
            name="ck_students_status",
        ),
        CheckConstraint(
            "admission_kind IS NULL OR admission_kind IN ('FRESHMAN','TRANSFER','READMISSION')",
            name="ck_students_admission_kind",
        ),
        CheckConstraint(
            "entry_track IS NULL OR entry_track IN ('KO_GENERAL','KO_ARTS','ENGLISH')",
            name="ck_students_entry_track",
        ),
        CheckConstraint(
            "admission_term IS NULL OR admission_term ~ '^[0-9]{4}-[12]$'",
            name="ck_students_admission_term",
        ),
        UniqueConstraint("tenant_id", "student_no", name="uq_students_tenant_no"),
        Index("ix_students_tenant", "tenant_id"),
        Index("ix_students_tenant_status", "tenant_id", "academic_status"),
    )


class IllegalStayConfirmation(Base, CreatedAtMixin):
    __tablename__ = "illegal_stay_confirmations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    confirmed_date: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str | None] = mapped_column(String(100))
    # 불법체류확정여부 — only 확정 rows count toward the indicator numerator.
    confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    # 출입국기관통보여부 — evidence metadata; does not affect the calculation.
    notified: Mapped[bool | None] = mapped_column(Boolean)
    # IEQAS v2.3 form (5) (migration 0028).
    row_no: Mapped[int | None] = mapped_column(Integer)
    staff: Mapped[str | None] = mapped_column(String(100))  # 담당자

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "student_no", name="uq_illegal_conf_tenant_student"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "student_no"],
            ["students.tenant_id", "students.student_no"],
            ondelete="CASCADE",
            name="fk_illegal_conf_student",
        ),
        Index("ix_illegal_conf_tenant", "tenant_id"),
        Index("ix_illegal_conf_tenant_date", "tenant_id", "confirmed_date"),
    )


class VisaRecord(Base, TimestampMixin):
    __tablename__ = "visa_records"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    visa_type: Mapped[str | None] = mapped_column(String(20))
    issue_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    extension_applied: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    extension_status: Mapped[str | None] = mapped_column(String(30))
    extension_apply_date: Mapped[date | None] = mapped_column(Date)
    appointment_at: Mapped[date | None] = mapped_column(Date)
    appointment_reason: Mapped[str | None] = mapped_column(String(100))
    appointment_org: Mapped[str | None] = mapped_column(String(100))

    __table_args__ = (
        UniqueConstraint("tenant_id", "student_no", name="uq_visa_tenant_student"),
        ForeignKeyConstraint(
            ["tenant_id", "student_no"],
            ["students.tenant_id", "students.student_no"],
            ondelete="CASCADE",
            name="fk_visa_student",
        ),
        Index("ix_visa_tenant", "tenant_id"),
        Index("ix_visa_tenant_expiry", "tenant_id", "expiry_date"),
    )


class VisaChangeRequest(Base, TimestampMixin):
    """비자 변경 예정 — a planned visa-type change (D-2→D-10 …) with workflow status.

    Entered from the UI (no university Excel carries this); aggregated by
    (from_visa, to_visa) for the 전환 흐름 chart.
    """

    __tablename__ = "visa_change_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    from_visa: Mapped[str | None] = mapped_column(String(20))
    to_visa: Mapped[str] = mapped_column(String(20), nullable=False)
    planned_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'PREPARING'")
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('PREPARING','SUBMITTED','APPROVED','REJECTED')",
            name="ck_visa_change_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "student_no"],
            ["students.tenant_id", "students.student_no"],
            ondelete="CASCADE",
            name="fk_visa_change_student",
        ),
        Index("ix_visa_change_tenant", "tenant_id"),
        Index("ix_visa_change_tenant_date", "tenant_id", "planned_date"),
    )


class DropoutRecord(Base, CreatedAtMixin):
    __tablename__ = "dropout_records"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    dropout_date: Mapped[date] = mapped_column(Date, nullable=False)      # 탈락일
    dropout_type: Mapped[str | None] = mapped_column(String(30))          # 자퇴/제적/미등록 등
    reason: Mapped[str | None] = mapped_column(String(200))               # 탈락사유

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "student_no", name="uq_dropout_tenant_student"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "student_no"],
            ["students.tenant_id", "students.student_no"],
            ondelete="CASCADE",
            name="fk_dropout_student",
        ),
        Index("ix_dropout_tenant", "tenant_id"),
        Index("ix_dropout_tenant_date", "tenant_id", "dropout_date"),
    )


class LawEducationCompletion(Base, CreatedAtMixin):
    __tablename__ = "law_education_completions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    completed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )  # 이수여부
    education_date: Mapped[date | None] = mapped_column(Date)   # 교육일
    education_hours: Mapped[int | None] = mapped_column(Integer)  # 교육시간
    # 차수 — links to a LawEducationSession; a completion only counts toward the
    # rate if its session included the mandatory topics (성폭력·성매매·가정폭력).
    session_no: Mapped[str | None] = mapped_column(String(20))
    # IEQAS v2.3 form (7) (migration 0028); session_no is the 프로그램ID.
    row_no: Mapped[int | None] = mapped_column(Integer)
    recognition_type: Mapped[str | None] = mapped_column(String(40))  # 인정구분
    is_claim: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )  # 비고 '소명'
    claim_reason: Mapped[int | None] = mapped_column(Integer)  # 소명 사유 (WO-V2, V3; migration 0034)
    claim_memo: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        # one row per student per 프로그램ID (form 7)
        UniqueConstraint(
            "tenant_id", "student_no", "session_no", name="uq_lawedu_tenant_student_session",
            postgresql_nulls_not_distinct=True,
        ),
        ForeignKeyConstraint(
            ["tenant_id", "student_no"],
            ["students.tenant_id", "students.student_no"],
            ondelete="CASCADE",
            name="fk_lawedu_student",
        ),
        Index("ix_lawedu_tenant", "tenant_id"),
        Index("ix_lawedu_tenant_completed", "tenant_id", "completed"),
    )


class LawEducationSession(Base, CreatedAtMixin):
    """한국법령교육 운영현황 (official sheet 03) — one row per training 차수 (session).
    A session only makes its completions count if it covered the mandatory topics.
    """

    __tablename__ = "law_education_sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    session_no: Mapped[str] = mapped_column(String(20), nullable=False)     # 차수
    education_date: Mapped[date | None] = mapped_column(Date)               # 교육일자
    hours: Mapped[int | None] = mapped_column(Integer)                      # 교육시간(h)
    topic: Mapped[str | None] = mapped_column(String(300))                 # 교육 주제
    # 필수주제(성폭력·성매매·가정폭력) 포함여부 — false 차수는 이수 인정 불가.
    mandatory_included: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    instructor: Mapped[str | None] = mapped_column(String(100))            # 강사/기관
    # IEQAS v2.3 form (9) (migration 0028): session_no = 프로그램ID, topic = 주요내용.
    name: Mapped[str | None] = mapped_column(String(200))                  # 프로그램명
    minutes: Mapped[int | None] = mapped_column(Integer)                   # 교육시간(분)

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "session_no", name="uq_lawsession_tenant_session"
        ),
        CheckConstraint("minutes > 0", name="ck_lawsession_minutes_pos"),
        Index("ix_lawsession_tenant", "tenant_id"),
    )


class TuitionRecord(Base, CreatedAtMixin):
    __tablename__ = "tuition_records"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    # 등록금납입액 (pre-v2.3; v2.3 uses billed_amount = 고지액).
    tuition_paid: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    scholarship: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, server_default=text("0")
    )  # 장학금수혜액
    # 실질적 생활비 지원 금액 (기숙사비 대납 등) — 편람상 '장학금'이 아니므로 순등록금
    # 산정 시 장학금에서 이 몫을 빼고 차감한다.
    living_support: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, server_default=text("0")
    )
    semester: Mapped[str | None] = mapped_column(String(10))  # 학기
    # 등록여부 — 미납 students are excluded from the burden average (official 산출표).
    registered: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    # IEQAS v2.3 form (6) (migration 0028); `scholarship` is the 장학금액 (원).
    row_no: Mapped[int | None] = mapped_column(Integer)
    billed_amount: Mapped[int | None] = mapped_column(BigInteger)  # 고지액 (감면 전, 원)
    paid_date: Mapped[date | None] = mapped_column(Date)           # 납부일자 (분할: 최종)
    payment_method: Mapped[str | None] = mapped_column(String(10))  # 완납 | 분할 | 일부
    refunded_or_leave: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )  # 휴학·자퇴·환불
    scholarship_type: Mapped[str | None] = mapped_column(String(20))   # 교내 / 교외 / 생활비성 …
    scholarship_paid_date: Mapped[date | None] = mapped_column(Date)  # 장학금 입금일자
    note: Mapped[str | None] = mapped_column(Text)                    # 비고 (지연사유 등)
    is_claim: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )  # 비고 '소명자'
    # WO-V2 (migration 0034): 소명 사유 (ieqas.domain.ROW_CLAIM_REASONS) and memo; NULL = 미입력.
    claim_reason: Mapped[int | None] = mapped_column(Integer)
    claim_memo: Mapped[str | None] = mapped_column(Text)
    # WO-19 (migration 0030); NULL = not entered.
    refunded: Mapped[bool | None] = mapped_column(Boolean)               # 환불여부 (T-14)
    returned_on: Mapped[date | None] = mapped_column(Date)               # 복학일 (T-15)
    scholarship_confirmed: Mapped[bool | None] = mapped_column(Boolean)  # 장학금 지급 확정 (T-16)
    scholarship_settled: Mapped[bool | None] = mapped_column(Boolean)    # 교비회계 결산서 반영 (T-16)

    __table_args__ = (
        # one row per student per semester (form 6); a row without 학기 stays one per student
        UniqueConstraint(
            "tenant_id", "student_no", "semester", name="uq_tuition_tenant_student_semester",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("billed_amount >= 0", name="ck_tuition_billed_nonneg"),
        ForeignKeyConstraint(
            ["tenant_id", "student_no"],
            ["students.tenant_id", "students.student_no"],
            ondelete="CASCADE",
            name="fk_tuition_student",
        ),
        Index("ix_tuition_tenant", "tenant_id"),
    )


class TopikScore(Base, CreatedAtMixin):
    __tablename__ = "topik_scores"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    applicant_type: Mapped[str] = mapped_column(String(20), nullable=False)  # NEW | ENROLLED
    # 인정유형 — TOPIK | KIIP | SEJONG | TOEFL | LANG_PROG. Non-TOPIK proofs (KIIP
    # 5단계, 세종학당, TOEFL 530 …) count as meeting the requirement (편람 대체 인정).
    competency_type: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'TOPIK'")
    )
    topik_level: Mapped[int | None] = mapped_column(Integer)                  # 1-6 (TOPIK only)
    recognized_level: Mapped[str | None] = mapped_column(String(30))          # 인정등급/이수단계
    test_type: Mapped[str | None] = mapped_column(String(20))                 # TOPIK/TOEFL/KIIP...
    test_date: Mapped[date | None] = mapped_column(Date)                      # 취득일

    __table_args__ = (
        CheckConstraint(
            "applicant_type IN ('NEW','ENROLLED')", name="ck_topik_applicant_type"
        ),
        UniqueConstraint("tenant_id", "student_no", name="uq_topik_tenant_student"),
        ForeignKeyConstraint(
            ["tenant_id", "student_no"],
            ["students.tenant_id", "students.student_no"],
            ondelete="CASCADE",
            name="fk_topik_student",
        ),
        Index("ix_topik_tenant", "tenant_id"),
        Index("ix_topik_tenant_type", "tenant_id", "applicant_type"),
    )


class AttendanceRecord(Base, CreatedAtMixin):
    __tablename__ = "attendance_records"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    attendance_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)  # 출석률(%)
    semester: Mapped[str | None] = mapped_column(String(10))
    # IEQAS v2.3 form (4) (migration 0028): 평균학점 for 재학 소명 ①.
    row_no: Mapped[int | None] = mapped_column(Integer)
    gpa: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))     # 0–4.5
    gpa_letter: Mapped[str | None] = mapped_column(String(3))      # A+ … F

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "student_no", name="uq_attendance_tenant_student"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "student_no"],
            ["students.tenant_id", "students.student_no"],
            ondelete="CASCADE",
            name="fk_attendance_student",
        ),
        Index("ix_attendance_tenant", "tenant_id"),
    )


class CounselingRecord(Base, CreatedAtMixin):
    """Counseling log (per CEO doc: profile tab 3 + Operations counseling log).
    Multiple records per student; lastCounsel = most recent counsel_date.
    """

    __tablename__ = "counseling_records"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    counsel_date: Mapped[date] = mapped_column(Date, nullable=False)
    counsel_type: Mapped[str | None] = mapped_column(String(50))
    memo: Mapped[str | None] = mapped_column(String(500))
    counselor: Mapped[str | None] = mapped_column(String(100))

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "student_no"],
            ["students.tenant_id", "students.student_no"],
            ondelete="CASCADE",
            name="fk_counsel_student",
        ),
        Index("ix_counsel_tenant", "tenant_id"),
        Index("ix_counsel_tenant_student", "tenant_id", "student_no"),
    )
