"""Operations tables.

- upload_batches: one row per confirmed Excel upload; feeds the 업로드 이력
  (upload history) list. More operations tables (alerts, counseling, complaints,
  notices) will join this module in later slices.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from database import Base
from models.mixins import CreatedAtMixin, TimestampMixin
from models.years import YearScoped


class UploadBatch(Base, YearScoped, CreatedAtMixin):
    __tablename__ = "upload_batches"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    template_code: Mapped[str] = mapped_column(String(40), nullable=False)  # STUDENT_INFO | ILLEGAL_STAY | ...
    uploader: Mapped[str | None] = mapped_column(String(100))
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    success_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    # IEQAS v2.3 (migration 0030): form code, upload options, warning / excluded counts, 집계 대조.
    meta: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index("ix_upload_batches_tenant_uploaded", "tenant_id", "uploaded_at"),
    )


class UploadMappingProfile(Base, TimestampMixin):
    """Saved column mapping for a university's non-standard Excel layout.

    Keyed by the header fingerprint (order-sensitive hash of the normalized
    header row): when the same tenant re-uploads a file with an identical header
    shape, the stored field→column-index mapping is applied automatically.
    """

    __tablename__ = "upload_mapping_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    template_code: Mapped[str] = mapped_column(String(40), nullable=False)  # STUDENT_INFO | ...
    header_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    mapping: Mapped[dict] = mapped_column(JSONB, nullable=False)  # {field: column index}
    name: Mapped[str | None] = mapped_column(String(100))

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "template_code", "header_fingerprint",
            name="uq_upload_mapping_profile",
        ),
        Index("ix_upload_mapping_tenant", "tenant_id"),
    )


class EvidenceItem(Base, TimestampMixin):
    """증빙자료 관리대장 (official sheet 15) — one row per evidence document, with a
    3-stage 제출 상태. Feeds Operations 증빙자료 + History 제출자료.
    """

    __tablename__ = "evidence_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    indicator: Mapped[str] = mapped_column(String(50), nullable=False)      # 지표/증빙 유형
    title: Mapped[str] = mapped_column(String(200), nullable=False)        # 증빙자료명
    related_sheet: Mapped[str | None] = mapped_column(String(10))          # 관련 시트 (01..15)
    # MISSING(미작성) | DRAFTING(작성중) | REVIEWED(검토완료) | SUBMITTED(제출완료)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'MISSING'")
    )
    manager: Mapped[str | None] = mapped_column(String(100))               # 담당자
    version: Mapped[str | None] = mapped_column(String(10))                # 버전
    last_modified: Mapped[date | None] = mapped_column(Date)               # 최종수정일/검토일
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))

    __table_args__ = (
        CheckConstraint(
            "status IN ('MISSING','DRAFTING','REVIEWED','SUBMITTED')",
            name="ck_evidence_status",
        ),
        Index("ix_evidence_tenant_sort", "tenant_id", "sort_order"),
    )


class Complaint(Base, TimestampMixin):
    """민원 처리 이력 — Operations 민원."""

    __tablename__ = "complaints"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    student_no: Mapped[str | None] = mapped_column(String(20))  # plain text (no FK)
    complaint_type: Mapped[str] = mapped_column(String(100), nullable=False)
    content: Mapped[str | None] = mapped_column(String(500))
    # RECEIVED(접수) | IN_PROGRESS(처리중) | RESOLVED(처리완료)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'RECEIVED'")
    )
    received_date: Mapped[date] = mapped_column(Date, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "status IN ('RECEIVED','IN_PROGRESS','RESOLVED')", name="ck_complaint_status"
        ),
        Index("ix_complaints_tenant_date", "tenant_id", "received_date"),
    )


class SupplementRequest(Base, TimestampMixin):
    """교육부 보완요청 사항 — History 보완요청."""

    __tablename__ = "supplement_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    received_date: Mapped[date] = mapped_column(Date, nullable=False)
    content: Mapped[str] = mapped_column(String(300), nullable=False)
    indicator: Mapped[str | None] = mapped_column(String(50))
    deadline: Mapped[date | None] = mapped_column(Date)
    # PENDING(대기) | IN_PROGRESS(처리중) | DONE(처리완료)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'PENDING'")
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','IN_PROGRESS','DONE')", name="ck_supplement_status"
        ),
        Index("ix_supplement_tenant_date", "tenant_id", "received_date"),
    )


class TenantEvent(Base, CreatedAtMixin):
    """Shared per-tenant to-do — 업무 타임라인 / 캘린더 rows (Google Tasks style:
    a date + a done checkbox). Any office member can toggle/edit; created_by
    kept for attribution."""

    __tablename__ = "tenant_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    href: Mapped[str | None] = mapped_column(String(200))
    done: Mapped[bool] = mapped_column(nullable=False, server_default=text("false"))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        Index("ix_tenant_events_tenant_date", "tenant_id", "event_date"),
    )


class ComplianceMilestone(Base):
    """GLOBAL annual IEQAS cycle dates (재적 기준일, 산정기간 종료, 모니터링
    제출 …) — no tenant_id; month/day recur every year, effective_year versions
    them like indicator_thresholds. Seeded by seeds/compliance_milestones.py;
    an MOE 공고 change is a row edit, not a deploy."""

    __tablename__ = "compliance_milestones"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    day: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    href: Mapped[str | None] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(String(300))
    effective_year: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        CheckConstraint("month BETWEEN 1 AND 12", name="ck_milestone_month"),
        CheckConstraint("day BETWEEN 1 AND 31", name="ck_milestone_day"),
        UniqueConstraint(
            "month", "day", "label", "effective_year", name="uq_compliance_milestones"
        ),
    )


class ActionRecord(Base, CreatedAtMixin):
    """조치내역 타임라인 — History 조치내역 (append-only)."""

    __tablename__ = "action_records"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    action_date: Mapped[date] = mapped_column(Date, nullable=False)
    actor: Mapped[str | None] = mapped_column(String(100))
    # SUBMISSION(green) | ALERT(amber) | INFO(blue)
    kind: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'INFO'")
    )

    __table_args__ = (
        CheckConstraint(
            "kind IN ('SUBMISSION','ALERT','INFO')", name="ck_action_kind"
        ),
        Index("ix_action_tenant_date", "tenant_id", "action_date"),
    )
