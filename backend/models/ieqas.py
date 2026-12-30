"""IEQAS v2.3 tables (migrations 0028–0031): what the calculation core (backend/ieqas)
reads besides students and the existing form tables, plus its rules and verdicts.

Values here use the core's own vocabulary (indicator keys such as ``lang_new``, school types
``univ4 | college | grad_univ``, Korean form text), because the core reads them as-is.
Every table except ``school_name_maps`` is per school; ``course_type`` is reserved (only
``degree`` for now, decision #46).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from database import Base
from models.mixins import CreatedAtMixin, TimestampMixin
from models.years import YearScoped

TEST_FAMILIES = (
    "TOPIK", "TOEFL_PBT", "TOEFL_CBT", "TOEFL_IBT", "IELTS", "CEFR", "TEPS", "NEW_TEPS",
    "KIIP", "SEJONG", "NONE",
)


def _in(column: str, values) -> str:
    return f"{column} IN (" + ",".join(f"'{v}'" for v in values) + ")"


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))


def _tenant() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)


def _course_type() -> Mapped[str]:
    return mapped_column(String(20), nullable=False, server_default=text("'degree'"))


class LanguageScore(Base, YearScoped, CreatedAtMixin):
    """Form (2) 공인언어능력: one row per test result (replaces topik_scores)."""

    __tablename__ = "language_scores"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    course_type: Mapped[str] = _course_type()
    row_no: Mapped[int | None] = mapped_column(Integer)
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    test_family: Mapped[str] = mapped_column(String(20), nullable=False)
    score: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    grade: Mapped[str | None] = mapped_column(String(10))
    test_date: Mapped[date | None] = mapped_column(Date)

    __table_args__ = (
        CheckConstraint(_in("test_family", TEST_FAMILIES), name="ck_language_scores_family"),
        ForeignKeyConstraint(
            ["tenant_id", "student_no", "eval_year"],
            ["students.tenant_id", "students.student_no", "students.eval_year"],
            ondelete="CASCADE",
            name="fk_language_scores_student",
        ),
        Index("ix_language_scores_tenant_student", "tenant_id", "student_no"),
    )


class ExemptionRecord(Base, YearScoped, TimestampMixin):
    """소명 (WO-08): 언어 신입 ①–⑩, 재학 ①–⑨ (U-07), 중도탈락 C-1 소명내용 1–3, and the 법령교육 소명 of a
    student without a form (7) row (WO-V3: code = 소명 사유, other_reason = 메모).

    Written by the form (2) / (8) uploads or the 소명 screen; the last save replaces the
    indicator's set. No FK to students: a 중도탈락 소명자 may be missing from the roster.
    """

    __tablename__ = "exemption_records"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    course_type: Mapped[str] = _course_type()
    indicator: Mapped[str] = mapped_column(String(20), nullable=False)  # lang_new | lang_enrolled | dropout | law_edu
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    code: Mapped[int] = mapped_column(Integer, nullable=False)
    other_reason: Mapped[str | None] = mapped_column(Text)
    evidence_ref: Mapped[str | None] = mapped_column(String(300))  # 증빙 ID column of the upload
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default=text("'claimed'"))
    source: Mapped[str] = mapped_column(String(10), nullable=False, server_default=text("'upload'"))
    term: Mapped[str | None] = mapped_column(String(10))  # 중도탈락 소명자 연도/학기
    pretest_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))  # 언어 ③ 사전평가 점수 (WO-R4)
    completed_on: Mapped[date | None] = mapped_column(Date)  # 언어 신입 ⑤ 어학연수 수료일

    __table_args__ = (
        CheckConstraint(_in("indicator", ("lang_new", "lang_enrolled", "dropout", "law_edu")),
                        name="ck_exemption_indicator"),
        CheckConstraint("code >= 1", name="ck_exemption_code_pos"),
        CheckConstraint(_in("status", ("claimed", "rejected", "hidden")), name="ck_exemption_status"),
        CheckConstraint(_in("source", ("upload", "manual")), name="ck_exemption_source"),
        Index("ix_exemption_tenant_indicator", "tenant_id", "indicator", "student_no"),
    )


class ClaimEvidenceFile(Base, YearScoped, TimestampMixin):
    """A 소명 증빙 file, attached to one student's 소명 for one indicator. Kept when the 소명
    rows are replaced. (Not the 증빙자료 관리대장 checklist — that is ``evidence_items``.)
    """

    __tablename__ = "claim_evidence_files"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    course_type: Mapped[str] = _course_type()
    indicator: Mapped[str] = mapped_column(String(20), nullable=False)
    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    file_name: Mapped[str] = mapped_column(String(300), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        CheckConstraint(
            _in("indicator", ("tuition", "law_edu", "lang_new", "lang_enrolled", "dropout")),
            name="ck_claim_evidence_indicator",
        ),
        CheckConstraint("size_bytes >= 0", name="ck_claim_evidence_size_nonneg"),
        Index("ix_claim_evidence_tenant_key", "tenant_id", "indicator", "student_no"),
    )


class DomesticTuitionInput(Base, YearScoped, TimestampMixin):
    """Form (10): 내국인 학부 ④ 학생 수, ⑤ 등록금 총액, ⑥ 장학금 총액 per semester, in won."""

    __tablename__ = "domestic_tuition_inputs"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    course_type: Mapped[str] = _course_type()
    semester: Mapped[str] = mapped_column(String(6), nullable=False)
    student_count: Mapped[int] = mapped_column(Integer, nullable=False)
    tuition_total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    scholarship_total: Mapped[int] = mapped_column(BigInteger, nullable=False)

    __table_args__ = (
        UniqueConstraint("tenant_id", "course_type", "semester", "eval_year", name="uq_domestic_tuition_semester"),
        CheckConstraint(
            "student_count >= 0 AND tuition_total >= 0 AND scholarship_total >= 0",
            name="ck_domestic_tuition_nonneg",
        ),
    )


class DeptFieldMap(Base, TimestampMixin):
    """학과 → 계열, used when form (1) leaves 계열 empty (WO-02)."""

    __tablename__ = "dept_field_maps"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    course_type: Mapped[str] = _course_type()
    department: Mapped[str] = mapped_column(String(120), nullable=False)
    field_group: Mapped[str] = mapped_column(String(120), nullable=False)

    __table_args__ = (
        UniqueConstraint("tenant_id", "course_type", "department", name="uq_dept_field_map"),
    )


class DisclosureValue(Base, YearScoped, TimestampMixin):
    """대학알리미 공시 values per indicator and base year, summed to school level.

    lang_enrolled (4-바-1): 학위과정 (degree) / 학위과정(대학원) (grad) columns.
    dropout (4-바-2): 학위과정 재적·탈락 over the 대학 and 대학원 files, plus optional
    소명 values (C-1 B10:D10).
    """

    __tablename__ = "disclosure_values"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    course_type: Mapped[str] = _course_type()
    indicator: Mapped[str] = mapped_column(String(20), nullable=False)
    title_year: Mapped[int] = mapped_column(Integer, nullable=False)
    base_year: Mapped[int] = mapped_column(Integer, nullable=False)
    enrolled_degree: Mapped[int | None] = mapped_column(Integer)
    enrolled_grad: Mapped[int | None] = mapped_column(Integer)
    topik_degree: Mapped[int | None] = mapped_column(Integer)
    topik_grad: Mapped[int | None] = mapped_column(Integer)
    english_track_degree: Mapped[int | None] = mapped_column(Integer)
    english_track_grad: Mapped[int | None] = mapped_column(Integer)
    english_country_degree: Mapped[int | None] = mapped_column(Integer)
    english_country_grad: Mapped[int | None] = mapped_column(Integer)
    enrolled: Mapped[int | None] = mapped_column(Integer)
    dropped: Mapped[int | None] = mapped_column(Integer)
    claimed_enrolled: Mapped[int | None] = mapped_column(Integer)
    claimed_dropped: Mapped[int | None] = mapped_column(Integer)
    mismatch_reason: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(10), nullable=False, server_default=text("'manual'"))
    source_file: Mapped[str | None] = mapped_column(String(300))

    __table_args__ = (
        UniqueConstraint("tenant_id", "course_type", "indicator", "base_year", "eval_year", name="uq_disclosure_value"),
        CheckConstraint(_in("indicator", ("lang_enrolled", "dropout")), name="ck_disclosure_indicator"),
        CheckConstraint(_in("source", ("manual", "import")), name="ck_disclosure_source"),
    )


class DisclosureEvidenceFile(Base, YearScoped, TimestampMixin):
    """A file attached to the 불일치 소명 of one 공시 indicator and base year (WO-09). The 사유 is
    ``DisclosureValue.mismatch_reason``; keyed by (indicator, base_year) so a re-imported 공시 file keeps it.
    """

    __tablename__ = "disclosure_evidence_files"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    course_type: Mapped[str] = _course_type()
    indicator: Mapped[str] = mapped_column(String(20), nullable=False)
    base_year: Mapped[int] = mapped_column(Integer, nullable=False)
    file_name: Mapped[str] = mapped_column(String(300), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        CheckConstraint(_in("indicator", ("lang_enrolled", "dropout")), name="ck_disclosure_evidence_indicator"),
        CheckConstraint("size_bytes >= 0", name="ck_disclosure_evidence_size_nonneg"),
        Index("ix_disclosure_evidence_tenant_key", "tenant_id", "indicator", "base_year"),
    )


class DisclosureImport(Base, YearScoped, CreatedAtMixin):
    """One imported 대학알리미 file and the rows matched to this school."""

    __tablename__ = "disclosure_imports"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    course_type: Mapped[str] = _course_type()
    file_name: Mapped[str] = mapped_column(String(300), nullable=False)
    file_kind: Mapped[str] = mapped_column(String(10), nullable=False)      # 4-1 | 4-2
    school_level: Mapped[str] = mapped_column(String(12), nullable=False)   # univ | college | grad | grad_univ
    title_year: Mapped[int] = mapped_column(Integer, nullable=False)
    base_year: Mapped[int] = mapped_column(Integer, nullable=False)
    totals: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    matched_rows: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    uploader: Mapped[str] = mapped_column(String(100), nullable=False, server_default=text("''"))

    __table_args__ = (
        CheckConstraint(_in("file_kind", ("4-1", "4-2")), name="ck_disclosure_import_kind"),
        CheckConstraint(
            _in("school_level", ("univ", "college", "grad", "grad_univ")), name="ck_disclosure_import_level"
        ),
        Index("ix_disclosure_imports_tenant_created", "tenant_id", "created_at"),
    )


class SchoolNameMap(Base, CreatedAtMixin):
    """Global campus-name aliases so 대학 and 대학원 공시 files add up per school."""

    __tablename__ = "school_name_maps"

    id: Mapped[uuid.UUID] = _pk()
    alias: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    canonical: Mapped[str] = mapped_column(String(200), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)


class RuleConfig(Base, CreatedAtMixin):
    """One threshold, tier, date or list value of the v2.3 Rule Engine (WO-03).

    Key: (indicator, track, school_type, course_type, year) + variant / param / tier; ``'*'``
    in track or school_type means "all". tenant_id NULL = national default (seeded from
    backend/ieqas/rules/seed); a tenant row overrides it. Read through
    ``ieqas.rules.loader.rule_from_row``.
    """

    __tablename__ = "rule_configs"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE")
    )
    rule_key: Mapped[str] = mapped_column(String(160), nullable=False)
    indicator: Mapped[str] = mapped_column(String(40), nullable=False)
    track: Mapped[str] = mapped_column(String(20), nullable=False)
    school_type: Mapped[str] = mapped_column(String(20), nullable=False)
    course_type: Mapped[str] = mapped_column(String(20), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    variant: Mapped[str] = mapped_column(String(40), nullable=False, server_default=text("''"))
    param: Mapped[str] = mapped_column(String(40), nullable=False, server_default=text("''"))
    tier: Mapped[int | None] = mapped_column(Integer)
    lower_bound: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    upper_bound: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    comparator: Mapped[str | None] = mapped_column(String(4))  # gte | gt | lte | lt | eq
    value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    value_text: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(10))
    outcome: Mapped[str | None] = mapped_column(String(10))  # pass | poor
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    mapping_key: Mapped[str | None] = mapped_column(String(160))  # key in 매핑표 'RuleEngine키'
    source: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(80), nullable=False, server_default=text("'확정'"))
    note: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "indicator", "track", "school_type", "course_type", "year", "variant", "param", "tier",
            name="uq_rule_configs_key",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(_in("track", ("new", "monitoring", "survey", "*")), name="ck_rule_configs_track"),
        CheckConstraint(
            _in("school_type", ("univ4", "college", "grad_univ", "*")), name="ck_rule_configs_school_type"
        ),
        CheckConstraint(
            "comparator IS NULL OR " + _in("comparator", ("gte", "gt", "lte", "lt", "eq")),
            name="ck_rule_configs_comparator",
        ),
        CheckConstraint("outcome IS NULL OR " + _in("outcome", ("pass", "poor")), name="ck_rule_configs_outcome"),
        Index("ix_rule_configs_lookup", "course_type", "year", "indicator"),
    )


class ReviewValue(Base, TimestampMixin):
    """대학 검토 값 (X-05, WO-20, migration 0031): the indicator value the school's reviewer writes
    next to SettleOn's automatic value, per stage (before = 소명 전, after = 소명 후)."""

    __tablename__ = "ieqas_review_values"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    course_type: Mapped[str] = _course_type()
    eval_year: Mapped[int] = mapped_column(Integer, nullable=False)
    indicator: Mapped[str] = mapped_column(String(20), nullable=False)
    stage: Mapped[str] = mapped_column(String(10), nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(9, 2), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'manual'"))
    note: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "course_type", "eval_year", "indicator", "stage", name="uq_review_value"),
        CheckConstraint(
            _in("indicator", ("illegal_stay", "dropout", "tuition", "law_edu", "lang_new", "lang_enrolled")),
            name="ck_review_indicator",
        ),
        CheckConstraint(_in("stage", ("before", "after")), name="ck_review_stage"),
        CheckConstraint(_in("source", ("manual", "workbook")), name="ck_review_source"),
    )


class VerdictResult(Base):
    """The track verdict (WO-11) per school and evaluation year; detail = the core's VerdictOut."""

    __tablename__ = "verdict_results"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    course_type: Mapped[str] = _course_type()
    eval_year: Mapped[int] = mapped_column(Integer, nullable=False)
    track: Mapped[str] = mapped_column(String(20), nullable=False)
    verdict: Mapped[str] = mapped_column(String(40), nullable=False)
    detail: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "course_type", "eval_year", name="uq_verdict_result"),
        CheckConstraint(_in("track", ("new", "monitoring", "survey")), name="ck_verdict_track"),
    )


class TenantBackup(Base, CreatedAtMixin):
    """A gzip JSON snapshot of the rows a data reset (WO §7 위험 구역: 자동 백업) or a 초안 삭제 deletes, taken before it."""

    __tablename__ = "tenant_backups"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    reason: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'reset'"))
    table_counts: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        CheckConstraint(_in("reason", ("reset", "draft")), name="ck_tenant_backup_reason"),
        Index("ix_tenant_backups_tenant", "tenant_id", "created_at"),
    )


class SupplementInput(Base, YearScoped, TimestampMixin):
    """A value typed on 보완 입력 (migration 0037). The form row holds it too, and that is what the calculation reads;
    this record says which values were typed, so an upload can tell what it is about to replace."""

    __tablename__ = "supplement_inputs"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    source: Mapped[str] = mapped_column(String(2), nullable=False)  # form number: 1, 6, 9
    field: Mapped[str] = mapped_column(String(40), nullable=False)  # form column key
    student_no: Mapped[str | None] = mapped_column(String(20))
    semester: Mapped[str | None] = mapped_column(String(10))
    program_id: Mapped[str | None] = mapped_column(String(20))
    value: Mapped[object] = mapped_column(JSONB, nullable=False)  # as stored in the form row
    # what the row held before the first entry; "선택"으로 되돌리기 puts it back (WO-H4, migration 0041)
    original: Mapped[object | None] = mapped_column(JSONB(none_as_null=True))
    # Its row went away with an undo (WO-U5). field "claim" holds the 소명 of such a row: {"reason", "memo"}.
    hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "source", "field", "student_no", "semester", "program_id", "eval_year",
                         name="uq_supplement_input", postgresql_nulls_not_distinct=True),
    )


class UploadUndo(Base, YearScoped, CreatedAtMixin):
    """What the last upload of the year replaced (WO-U5, migration 0038): ``api/services/ieqas_undo.py`` puts it back."""

    __tablename__ = "upload_undos"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("upload_batches.id", ondelete="CASCADE"), nullable=False
    )
    form: Mapped[str] = mapped_column(String(2), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)  # gzip JSON

    __table_args__ = (
        UniqueConstraint("tenant_id", "eval_year", name="uq_upload_undo_tenant_year"),
        Index("ix_upload_undos_batch", "batch_id"),
    )


class TenantYear(Base, TimestampMixin):
    """The 신청 트랙, 기준일 and 규모 values of a year the school is not working on now (WO-Y2, migration 0036).
    The current year's values are on ``tenants``; ``api/services/years.py`` moves them. A row of the current year is
    what it held when the school last left it. ``state`` 'draft' is the 초안 of the next year (WO-Y7, migration 0040)."""

    __tablename__ = "tenant_years"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    eval_year: Mapped[int] = mapped_column(Integer, nullable=False)
    settings: Mapped[dict] = mapped_column(JSONB, nullable=False)
    state: Mapped[str | None] = mapped_column(String(10))

    __table_args__ = (
        UniqueConstraint("tenant_id", "eval_year", name="uq_tenant_year"),
        CheckConstraint("state = 'draft'", name="ck_tenant_year_state"),
        Index("uq_tenant_year_draft", "tenant_id", unique=True, postgresql_where=text("state = 'draft'")),
    )


class YearClosing(Base):
    """One 마감 차수 of a school's 평가연도 (WO-U7, migration 0039). The year is closed while ``reopened_at`` is empty.
    ``frozen`` holds what the calculation needs besides the year's own rows, so a later change of the rules or of the
    school's profile does not change a closed year; ``content`` is the copy of its data and results."""

    __tablename__ = "year_closings"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    eval_year: Mapped[int] = mapped_column(Integer, nullable=False)
    round: Mapped[int] = mapped_column(Integer, nullable=False)  # 마감 차수
    summary: Mapped[dict] = mapped_column(JSONB, nullable=False)  # track, verdict, values, accepted warnings, row counts
    frozen: Mapped[dict] = mapped_column(JSONB, nullable=False, deferred=True)  # school, settings, dept_map, rules
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)  # gzip JSON
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    closed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    closed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reopened_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    reopen_reason: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("tenant_id", "eval_year", "round", name="uq_year_closing_round"),
        CheckConstraint("reopened_at IS NULL OR reopen_reason IS NOT NULL", name="ck_year_closing_reopened"),
        Index("uq_year_closing_closed", "tenant_id", "eval_year", unique=True,
              postgresql_where=text("reopened_at IS NULL")),
    )


class YearClosingFile(Base):
    """A 증빙 file of a closed year, each content once per school; the closing's rows name it by ``sha256``."""

    __tablename__ = "year_closing_files"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True
    )
    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)


REPORT_TRACKS = ("new", "monitoring", "survey")


class ReportFile(Base, YearScoped, CreatedAtMixin):
    """A report that was made (WO-29, migrations 0042 and 0044). Making it again adds a row; none is changed."""

    __tablename__ = "report_files"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    track: Mapped[str] = mapped_column(String(20), nullable=False)
    is_draft: Mapped[bool] = mapped_column(Boolean, nullable=False)  # made while the year was a 초안
    with_cover: Mapped[bool] = mapped_column(Boolean, nullable=False)  # 표지·목차 포함
    # 정성 미완: a 신규인증 report made before all its 정성 지표 were 완료 or 해당없음
    unfinished: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # the 마감 차수 whose values it holds; empty while the year was open
    closing_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("year_closings.id", ondelete="SET NULL")
    )
    rule_year: Mapped[int] = mapped_column(Integer, nullable=False)  # 기준값 버전 (effective_year)
    file_name: Mapped[str] = mapped_column(String(300), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        CheckConstraint(_in("track", REPORT_TRACKS), name="ck_report_file_track"),
        Index("ix_report_files_tenant_year", "tenant_id", "eval_year", "track", "created_at"),
    )


class ReportInput(Base, YearScoped, TimestampMixin):
    """What the staff say about the files of a report, per 평가연도 and track: the ticks of 제출 파일 준비 (``ready.*``).
    A ``video30_rule`` from before 2026-12-30 is no longer read: that text is ``tenants.video30_rule_text``."""

    __tablename__ = "report_inputs"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    track: Mapped[str] = mapped_column(String(20), nullable=False)
    field: Mapped[str] = mapped_column(String(40), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        CheckConstraint(_in("track", REPORT_TRACKS), name="ck_report_input_track"),
        UniqueConstraint("tenant_id", "eval_year", "track", "field", name="uq_report_input"),
    )


QUALITATIVE_CODES = ("1-1", "1-2", "2-2", "2-3", "3-2", "3-3")  # ieqas/qualitative/indicators.yaml


class QualitativeText(Base, YearScoped, TimestampMixin):
    """What the staff wrote for one 정성 지표 (WO-33, migration 0043). No track: 신규인증 prints it, 모니터링 schools use
    it for the 우수사례."""

    __tablename__ = "qualitative_texts"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    code: Mapped[str] = mapped_column(String(10), nullable=False)
    doc: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("""'{"type": "doc", "content": []}'::jsonb"""))
    not_applicable: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # 별첨1 표 입력 of the 신규인증 (migration 0045): the numbers of its A-1, B-2 or B-3 sheet, ieqas/qualitative/tables.py
    form: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    na_reason: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    written_by: Mapped[str] = mapped_column(String(10), nullable=False, server_default=text("'manual'"))  # ai: later
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 완료로 표시: the 담당자 확인
    done_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))  # one more with every save
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        CheckConstraint(_in("code", QUALITATIVE_CODES), name="ck_qualitative_text_code"),
        CheckConstraint(_in("written_by", ("manual", "ai")), name="ck_qualitative_text_written_by"),
        UniqueConstraint("tenant_id", "eval_year", "code", name="uq_qualitative_text"),
    )


class QualitativeFile(Base, YearScoped, TimestampMixin):
    """A file attached to a 정성 지표. ``ai_allowed`` is only kept: no file is sent anywhere."""

    __tablename__ = "qualitative_files"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    code: Mapped[str] = mapped_column(String(10), nullable=False)
    file_name: Mapped[str] = mapped_column(String(300), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    is_proof: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))  # 별첨2
    report_page: Mapped[int | None] = mapped_column(Integer)  # 보고서에 적을 쪽수
    ai_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    no_personal_data_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # what ai_allowed needs
    no_personal_data_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        CheckConstraint(_in("code", QUALITATIVE_CODES), name="ck_qualitative_file_code"),
        CheckConstraint("report_page >= 1", name="ck_qualitative_file_page"),
        CheckConstraint("NOT ai_allowed OR no_personal_data_at IS NOT NULL", name="ck_qualitative_file_ai"),
        Index("ix_qualitative_files_tenant_year", "tenant_id", "eval_year", "code", "created_at"),
    )


class QualitativeImage(Base, YearScoped, CreatedAtMixin):
    """A picture inside a :class:`QualitativeText`, which names it by id."""

    __tablename__ = "qualitative_images"

    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    content_type: Mapped[str] = mapped_column(String(20), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (Index("ix_qualitative_images_tenant_year", "tenant_id", "eval_year"),)
