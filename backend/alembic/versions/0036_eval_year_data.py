"""평가연도 on every raw-data table, and one row per school and year (WO-U6, Y2; design WO-U8 stage 1).

Until now a school had one set of data and an upload replaced it whatever the year. Each row of the form data, 소명,
공시 and upload history now belongs to a 평가연도, and the unique keys and the links to students include it. Rows that
exist get the school's current 평가연도.

  tenant_years   the 신청 트랙, 기준일 and 규모 values of the years a school is not working on now. The current
                 year's values stay on ``tenants`` (api/services/years.py moves them).

비자, 비자 변경 and 상담 records belong to the student, not to a year: they lose their link to one roster row, so a new
roster no longer deletes them.

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-24
"""

from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None

YEAR_TABLES = (
    "students", "language_scores", "topik_scores", "tuition_records", "law_education_sessions",
    "law_education_completions", "attendance_records", "illegal_stay_confirmations", "dropout_records",
    "domestic_tuition_inputs", "exemption_records", "claim_evidence_files", "disclosure_values",
    "disclosure_evidence_files", "disclosure_imports", "upload_batches",
)
# table, constraint, columns between tenant_id and eval_year, NULLS NOT DISTINCT. The year comes last so that a lookup by
# 학번 can use the index: the year of a query is a subselect (models/years.py), which cannot narrow an index scan.
UNIQUES = (
    ("students", "uq_students_tenant_no", "student_no", False),
    ("illegal_stay_confirmations", "uq_illegal_conf_tenant_student", "student_no", False),
    ("dropout_records", "uq_dropout_tenant_student", "student_no", False),
    ("topik_scores", "uq_topik_tenant_student", "student_no", False),
    ("attendance_records", "uq_attendance_tenant_student", "student_no", False),
    ("law_education_sessions", "uq_lawsession_tenant_session", "session_no", False),
    ("law_education_completions", "uq_lawedu_tenant_student_session", "student_no, session_no", True),
    ("tuition_records", "uq_tuition_tenant_student_semester", "student_no, semester", True),
    ("domestic_tuition_inputs", "uq_domestic_tuition_semester", "course_type, semester", False),
    ("disclosure_values", "uq_disclosure_value", "course_type, indicator, base_year", False),
)
YEAR_LINKS = (  # table, foreign key to the student of the same year
    ("illegal_stay_confirmations", "fk_illegal_conf_student"),
    ("dropout_records", "fk_dropout_student"),
    ("law_education_completions", "fk_lawedu_student"),
    ("tuition_records", "fk_tuition_student"),
    ("topik_scores", "fk_topik_student"),
    ("attendance_records", "fk_attendance_student"),
    ("language_scores", "fk_language_scores_student"),
)
STUDENT_LINKS = (  # table, foreign key dropped
    ("visa_records", "fk_visa_student"),
    ("visa_change_requests", "fk_visa_change_student"),
    ("counseling_records", "fk_counsel_student"),
)


def _drop_links() -> None:
    for table, name in YEAR_LINKS:
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {name}")


def _keys(year: bool) -> None:
    suffix = ", eval_year" if year else ""
    for table, name, columns, nulls in UNIQUES:
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {name}")
        op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} "
                   f"UNIQUE {'NULLS NOT DISTINCT ' if nulls else ''}(tenant_id, {columns}{suffix})")
    for table, name in YEAR_LINKS + (() if year else STUDENT_LINKS):
        op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} FOREIGN KEY (tenant_id, student_no{suffix}) "
                   f"REFERENCES students (tenant_id, student_no{suffix}) ON DELETE CASCADE")


def upgrade() -> None:
    op.execute("UPDATE tenants SET eval_year = 2026 WHERE eval_year IS NULL")  # what the app read a NULL as
    op.execute("ALTER TABLE tenants ALTER COLUMN eval_year SET DEFAULT 2026, ALTER COLUMN eval_year SET NOT NULL")
    op.execute("""
        CREATE TABLE tenant_years (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            eval_year   INTEGER NOT NULL,
            settings    JSONB NOT NULL,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_tenant_year UNIQUE (tenant_id, eval_year)
        )
    """)

    for table in YEAR_TABLES:
        op.execute(f"ALTER TABLE {table} ADD COLUMN eval_year INTEGER")
        op.execute(f"UPDATE {table} d SET eval_year = t.eval_year FROM tenants t WHERE t.id = d.tenant_id")
        op.execute(f"ALTER TABLE {table} ALTER COLUMN eval_year SET NOT NULL")
    _drop_links()
    for table, name in STUDENT_LINKS:
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {name}")
    _keys(year=True)


def downgrade() -> None:
    """Back to one set of data per school: the current year's. Refuses while another year holds rows."""
    for table in YEAR_TABLES:
        op.execute(f"""
            DO $$ BEGIN
                IF EXISTS (SELECT 1 FROM {table} d JOIN tenants t ON t.id = d.tenant_id
                           WHERE d.eval_year <> t.eval_year) THEN
                    RAISE EXCEPTION '{table} has rows of another 평가연도: restore the backup instead';
                END IF;
            END $$
        """)
    _drop_links()
    for table, _ in STUDENT_LINKS:  # records of students no longer on the roster, as the old link required
        op.execute(f"DELETE FROM {table} r WHERE NOT EXISTS (SELECT 1 FROM students s "
                   "WHERE s.tenant_id = r.tenant_id AND s.student_no = r.student_no)")
    _keys(year=False)
    for table in YEAR_TABLES:
        op.execute(f"ALTER TABLE {table} DROP COLUMN eval_year")
    op.execute("DROP TABLE tenant_years")
    op.execute("ALTER TABLE tenants ALTER COLUMN eval_year DROP NOT NULL, ALTER COLUMN eval_year DROP DEFAULT")
