"""Rule Engine tables (from the CEO doc's authoritative DDL).

Structure kept as specified; only correctness fixes applied:
  * indicator_thresholds UNIQUE: 'applicator_type' typo -> 'applicant_type'.
  * Both UNIQUEs use NULLS NOT DISTINCT (PG15+) so NULL region/applicant_type
    collapse for dedup — and so the recalc upsert ON CONFLICT actually matches
    for non-language indicators instead of inserting duplicate result rows.
  * Added FKs (indicator_code -> indicators.code; tenant_id -> tenants.id) and
    CHECK constraints on enum-ish varchars.
  * Added nullable name_en on indicators (frontend is English-labeled).

These three config tables are GLOBAL (no tenant_id): MOE standards are shared
across universities. Only indicator_results is tenant-scoped.
"""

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
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from database import Base
from models.mixins import CreatedAtMixin


class Indicator(Base, CreatedAtMixin):
    __tablename__ = "indicators"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name_kr: Mapped[str] = mapped_column(String(100), nullable=False)
    name_en: Mapped[str | None] = mapped_column(String(100))  # addition to CEO shape
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False)


class IndicatorThreshold(Base, CreatedAtMixin):
    """One row per (indicator x cert-status x school-type x region x
    applicant-type x enrollment-bucket x effective-year). Data rows express all
    differences between indicators — no per-indicator branching in code.
    """

    __tablename__ = "indicator_thresholds"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    indicator_code: Mapped[str] = mapped_column(
        String(50), ForeignKey("indicators.code"), nullable=False
    )
    certification_status: Mapped[str] = mapped_column(String(20), nullable=False)
    school_type: Mapped[str] = mapped_column(String(20), nullable=False)
    region: Mapped[str | None] = mapped_column(String(20))          # TUITION_BURDEN only
    applicant_type: Mapped[str | None] = mapped_column(String(20))  # language only
    min_students: Mapped[int | None] = mapped_column(Integer)
    max_students: Mapped[int | None] = mapped_column(Integer)       # NULL = unlimited
    judge_type: Mapped[str] = mapped_column(String(10), nullable=False)   # COUNT | RATIO
    comparator: Mapped[str] = mapped_column(String(5), nullable=False)    # LT|LTE|GT|GTE
    threshold_value: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    required_grade: Mapped[str | None] = mapped_column(String(20))  # TOPIK_2|TOPIK_3|TOPIK_4
    effective_year: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(
            "certification_status IN ('CERTIFIED','NOT_CERTIFIED')",
            name="ck_thr_cert_status",
        ),
        CheckConstraint(
            "school_type IN ('4YEAR','COLLEGE','GRAD_SCHOOL')", name="ck_thr_school_type"
        ),
        CheckConstraint(
            "region IS NULL OR region IN ('METRO','NON_METRO')", name="ck_thr_region"
        ),
        CheckConstraint(
            # RELAXED = 중도탈락 통과 시 불법체류율 완화 기준 행 (편람 p.18)
            "applicant_type IS NULL OR applicant_type IN ('NEW','ENROLLED','RELAXED')",
            name="ck_thr_applicant_type",
        ),
        CheckConstraint("judge_type IN ('COUNT','RATIO')", name="ck_thr_judge_type"),
        CheckConstraint(
            "comparator IN ('LT','LTE','GT','GTE')", name="ck_thr_comparator"
        ),
        UniqueConstraint(
            "indicator_code",
            "certification_status",
            "school_type",
            "region",
            "applicant_type",
            "min_students",
            "effective_year",
            name="uq_indicator_thresholds",
            postgresql_nulls_not_distinct=True,
        ),
    )


class RiskStatusRule(Base, CreatedAtMixin):
    """3-level risk classification. ILLEGAL_STAY only in Phase 1-A."""

    __tablename__ = "risk_status_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    indicator_code: Mapped[str] = mapped_column(
        String(50), ForeignKey("indicators.code"), nullable=False
    )
    status_code: Mapped[str] = mapped_column(String(30), nullable=False)
    comparator: Mapped[str] = mapped_column(String(5), nullable=False)
    threshold_value: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    school_type: Mapped[str | None] = mapped_column(String(20))
    min_students: Mapped[int | None] = mapped_column(Integer)
    max_students: Mapped[int | None] = mapped_column(Integer)
    effective_year: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "status_code IN ('NORMAL','CERTIFICATION_RISK','INVESTIGATION_RISK')",
            name="ck_rsr_status",
        ),
        CheckConstraint(
            "comparator IN ('LT','LTE','GT','GTE')", name="ck_rsr_comparator"
        ),
        CheckConstraint(
            "school_type IS NULL OR school_type IN ('4YEAR','COLLEGE','GRAD_SCHOOL')",
            name="ck_rsr_school_type",
        ),
    )


class IndicatorResult(Base):
    """Computed per-tenant, per-year outcome. Every screen reads from here.

    Upsert target for the recalc pipeline via ON CONFLICT on uq_indicator_results
    — which relies on NULLS NOT DISTINCT to match rows where applicant_type IS NULL.
    """

    __tablename__ = "indicator_results"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    indicator_code: Mapped[str] = mapped_column(
        String(50), ForeignKey("indicators.code"), nullable=False
    )
    eval_year: Mapped[int] = mapped_column(Integer, nullable=False)
    applicant_type: Mapped[str | None] = mapped_column(String(20))
    numerator: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    denominator: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    calculated_value: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    passed: Mapped[bool | None] = mapped_column(Boolean)
    risk_status: Mapped[str | None] = mapped_column(String(30))  # ILLEGAL_STAY only
    threshold_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("indicator_thresholds.id")
    )
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    # IEQAS v2.3 (migration 0029). stage: before | after (소명 전/후) for engine rows;
    # NULL = one value per year (imported history and rows written before v2.3).
    stage: Mapped[str | None] = mapped_column(String(10))
    track: Mapped[str | None] = mapped_column(String(20))
    course_type: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'degree'")
    )
    status: Mapped[str | None] = mapped_column(String(20))       # ok | not_computable | excluded | missing_input
    judgment: Mapped[str | None] = mapped_column(String(20))     # met | not_met | poor | not_poor
    threshold_text: Mapped[str | None] = mapped_column(String(200))
    detail: Mapped[dict | None] = mapped_column(JSONB)            # cells, warnings, rows, margin, unit

    __table_args__ = (
        CheckConstraint(
            "applicant_type IS NULL OR applicant_type IN ('NEW','ENROLLED')",
            name="ck_res_applicant_type",
        ),
        CheckConstraint(
            "risk_status IS NULL OR risk_status IN "
            "('NORMAL','CERTIFICATION_RISK','INVESTIGATION_RISK')",
            name="ck_res_risk_status",
        ),
        CheckConstraint(
            "stage IS NULL OR stage IN ('before','after')", name="ck_indicator_results_stage"
        ),
        CheckConstraint(
            "status IS NULL OR status IN ('ok','not_computable','excluded','missing_input')",
            name="ck_indicator_results_status",
        ),
        CheckConstraint(
            "judgment IS NULL OR judgment IN ('met','not_met','poor','not_poor')",
            name="ck_indicator_results_judgment",
        ),
        UniqueConstraint(
            "tenant_id",
            "indicator_code",
            "eval_year",
            "applicant_type",
            "stage",
            name="uq_indicator_results",
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_indicator_results_tenant_year", "tenant_id", "eval_year"),
    )
