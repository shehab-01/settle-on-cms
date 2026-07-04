"""Foundation tables: tenants, users, audit_logs."""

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
    )


class User(Base, TimestampMixin):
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
        String(20), nullable=False, server_default=text("'pending'")
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(
            "role IN ('super_admin','admin','international_office_member')",
            name="ck_users_role",
        ),
        CheckConstraint(
            "status IN ('pending','active','inactive')", name="ck_users_status"
        ),
        Index("ix_users_tenant_id", "tenant_id"),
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
