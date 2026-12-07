"""Foundation tables: tenants, users, auth_tokens, audit_logs."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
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
    # Active 평가연도. NULL → api/config.DEFAULT_EVAL_YEAR.
    eval_year: Mapped[int | None] = mapped_column(Integer)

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
