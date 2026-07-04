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
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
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
    nationality: Mapped[str | None] = mapped_column(String(50))
    birth_date: Mapped[date | None] = mapped_column(Date)
    admission_ym: Mapped[str | None] = mapped_column(String(7))
    department: Mapped[str | None] = mapped_column(String(100))
    major: Mapped[str | None] = mapped_column(String(100))
    degree_program: Mapped[str | None] = mapped_column(String(20))
    academic_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'ENROLLED'")
    )
    advisor_professor: Mapped[str | None] = mapped_column(String(100))
    staff_manager: Mapped[str | None] = mapped_column(String(100))
    visa_type: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))

    __table_args__ = (
        CheckConstraint(
            "degree_program IS NULL OR "
            "degree_program IN ('UNDERGRAD','MASTERS','DOCTORAL')",
            name="ck_students_degree",
        ),
        CheckConstraint(
            "academic_status IN ('ENROLLED','LEAVE','GRADUATED','EXPELLED')",
            name="ck_students_status",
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
    appointment_at: Mapped[date | None] = mapped_column(Date)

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

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "student_no", name="uq_lawedu_tenant_student"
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


class TuitionRecord(Base, CreatedAtMixin):
    __tablename__ = "tuition_records"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    tuition_paid: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)  # 등록금납입액
    scholarship: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, server_default=text("0")
    )  # 장학금수혜액
    semester: Mapped[str | None] = mapped_column(String(10))  # 학기

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "student_no", name="uq_tuition_tenant_student"
        ),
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
    topik_level: Mapped[int | None] = mapped_column(Integer)                  # 1-6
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
