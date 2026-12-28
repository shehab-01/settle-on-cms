"""Foundation tables: tenants, users, auth_tokens, audit_logs."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from database import Base
from models.mixins import CreatedAtMixin, TimestampMixin


class Tenant(Base, TimestampMixin):
    """A university. This row IS the 대학 기준 설정 baseline that anchors every
    Rule Engine judgment.
    """

    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    slug: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)

    school_type: Mapped[str] = mapped_column(String(20), nullable=False)
    certification_status: Mapped[str] = mapped_column(String(20), nullable=False)
    region: Mapped[str] = mapped_column(String(20), nullable=False)
    enrollment_count: Mapped[int] = mapped_column(Integer, nullable=False)
    # Baseline avg net tuition per domestic student — the denominator of the
    # tuition-burden ratio. Set once in the institution config.
    domestic_avg_net_tuition: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    # 신입 유학생 수 (직전년도 2학기 + 평가연도 1학기 신·편입) — the LANGUAGE(NEW)
    # denominator. NULL → the calc falls back to the uploaded NEW-row count.
    new_student_count: Mapped[int | None] = mapped_column(Integer)
    # The current 평가연도: the year of the raw data every screen reads (models/years.py).
    eval_year: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("2026"))

    # --- IEQAS v2.3 대학 기준 설정 (WO-01, migration 0027) ---------------------
    # certification_status / region / enrollment_count / domestic_avg_net_tuition /
    # new_student_count above are pre-v2.3 and go once nothing reads them (decision #44).
    track: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'monitoring'")
    )  # new | monitoring | survey
    # 시·도; 수도권 is decided by rule REGION_CAPITAL. NULL → legacy `region` (decision #50).
    sido: Mapped[str | None] = mapped_column(String(20))
    # 본교/분교 on the cover of the 보고서 (WO-23)
    campus: Mapped[str] = mapped_column(String(10), nullable=False, server_default=text("'main'"))
    # U-12: a school running 4년제 and 전문대 together uses the 4년제 form and rules.
    integrated_with_college: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    course_type: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'degree'")
    )
    tuition_basis_option: Mapped[str] = mapped_column(
        String(10), nullable=False, server_default=text("'option1'")
    )
    law_basis_option: Mapped[str] = mapped_column(
        String(10), nullable=False, server_default=text("'option1'")
    )
    # B-1 option: students who left after the basis date may be excluded from ①.
    law_exclude_leavers: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    # U-01: NEW TEPS threshold 326 (신청서식) or 202 (신구대조표).
    new_teps_basis: Mapped[str] = mapped_column(
        String(10), nullable=False, server_default=text("'form_326'")
    )
    # Two populations: 불법체류 tier = 4.1 재적 (+공동운영생·교환·방문);
    # 중도탈락 tier = 공시 4-바-2 총계(A) (U-05).
    enrolled_foreign_count: Mapped[int | None] = mapped_column(Integer)
    total_foreign_count: Mapped[int | None] = mapped_column(Integer)
    # 신입 유학생 수: counted from form (1) by default; a value here overrides (N-03).
    new_foreign_override_degree: Mapped[int | None] = mapped_column(Integer)
    new_foreign_override_grad: Mapped[int | None] = mapped_column(Integer)
    # 법무부-notified count if the school has it; otherwise estimated from form (5).
    illegal_stay_count_official: Mapped[int | None] = mapped_column(Integer)
    # 실태조사 핵심3 단순동영상 30% 규정 (WO-12).
    video30_rule_exists: Mapped[bool | None] = mapped_column(Boolean)
    video30_rule_text: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))

    __table_args__ = (
        CheckConstraint(
            "school_type IN ('4YEAR','COLLEGE','GRAD_SCHOOL')",
            name="ck_tenants_school_type",
        ),
        CheckConstraint(
            "certification_status IN ('CERTIFIED','NOT_CERTIFIED')",
            name="ck_tenants_cert_status",
        ),
        CheckConstraint("region IN ('METRO','NON_METRO')", name="ck_tenants_region"),
        CheckConstraint("enrollment_count >= 0", name="ck_tenants_enrollment_nonneg"),
        CheckConstraint(
            "new_student_count >= 0", name="ck_tenants_new_student_nonneg"
        ),
        CheckConstraint("track IN ('new','monitoring','survey')", name="ck_tenants_track"),
        CheckConstraint("campus IN ('main','branch')", name="ck_tenants_campus"),
        CheckConstraint(
            "tuition_basis_option IN ('option1','option2')", name="ck_tenants_tuition_basis"
        ),
        CheckConstraint(
            "law_basis_option IN ('option1','option2')", name="ck_tenants_law_basis"
        ),
        CheckConstraint(
            "new_teps_basis IN ('form_326','table_202')", name="ck_tenants_new_teps"
        ),
        CheckConstraint(
            "enrolled_foreign_count >= 0 AND total_foreign_count >= 0 "
            "AND new_foreign_override_degree >= 0 AND new_foreign_override_grad >= 0 "
            "AND illegal_stay_count_official >= 0",
            name="ck_tenants_ieqas_counts_nonneg",
        ),
    )


class User(Base, TimestampMixin):
    """An account. Invite-only: an admin creates the row (status 'invited', no
    password); the person sets a password from the emailed link, which makes the
    account 'active'. Only 'active' accounts can sign in.
    """

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=True
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'invited'")
    )
    # argon2id hash; NULL until the invite is accepted (or a reset completes).
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # Sessions issued before this instant are rejected (password change = logout everywhere).
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_login_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(
            "role IN ('super_admin','admin','international_office_member')",
            name="ck_users_role",
        ),
        CheckConstraint(
            "status IN ('invited','active','inactive')", name="ck_users_status"
        ),
        Index("ix_users_tenant_id", "tenant_id"),
    )


class AuthToken(Base, CreatedAtMixin):
    """A live one-time email link (invite or password reset).

    Only the SHA-256 of the token is stored. Rows are deleted when consumed, and a
    new token for the same user + purpose replaces the old one.
    """

    __tablename__ = "auth_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        CheckConstraint("purpose IN ('invite','reset')", name="ck_auth_tokens_purpose"),
        Index("ix_auth_tokens_user_id", "user_id"),
    )


class AuditLog(Base, CreatedAtMixin):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT")
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    target_type: Mapped[str | None] = mapped_column(String(50))
    target_id: Mapped[str | None] = mapped_column(String(100))
    meta: Mapped[dict | None] = mapped_column(JSONB)

    __table_args__ = (
        Index("ix_audit_logs_tenant_created", "tenant_id", "created_at"),
    )
