"""IEQAS v2.3 uploads (Phase 3): replace-on-confirm keys, WO-19 tuition fields, batch details.

  tuition_records            one row per student per semester (was per student):
                             uq_tuition_tenant_student → uq_tuition_tenant_student_semester
                             (NULLS NOT DISTINCT, so rows without a 학기 stay one per student)
                             + refunded (환불여부, T-14), returned_on (복학일, T-15),
                               scholarship_confirmed (지급 확정), scholarship_settled
                               (교비회계 결산서 반영) (T-16); NULL = not entered.
                             tuition_paid keeps 납입액 / 납부액 (U-18: a school whose file holds
                             납부액 stores it here and leaves billed_amount empty).
  law_education_completions  one row per student per 프로그램ID (session_no):
                             uq_lawedu_tenant_student → uq_lawedu_tenant_student_session
  upload_batches             + meta (JSONB): form code, options (고지액/납부액, wide layout),
                             warning / excluded counts, 집계 대조 and its reason.

Downgrade keeps one row per student (the first by row number) before restoring the old keys.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-22
"""

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE tuition_records DROP CONSTRAINT uq_tuition_tenant_student;")
    op.execute(
        "ALTER TABLE tuition_records ADD CONSTRAINT uq_tuition_tenant_student_semester "
        "UNIQUE NULLS NOT DISTINCT (tenant_id, student_no, semester);"
    )
    op.execute(
        """
        ALTER TABLE tuition_records
            ADD COLUMN refunded BOOLEAN,
            ADD COLUMN returned_on DATE,
            ADD COLUMN scholarship_confirmed BOOLEAN,
            ADD COLUMN scholarship_settled BOOLEAN;
        """
    )

    op.execute("ALTER TABLE law_education_completions DROP CONSTRAINT uq_lawedu_tenant_student;")
    op.execute(
        "ALTER TABLE law_education_completions ADD CONSTRAINT uq_lawedu_tenant_student_session "
        "UNIQUE NULLS NOT DISTINCT (tenant_id, student_no, session_no);"
    )

    op.execute("ALTER TABLE upload_batches ADD COLUMN meta JSONB NOT NULL DEFAULT '{}'::jsonb;")


def _keep_first_per_student(table: str) -> None:
    op.execute(
        f"""
        DELETE FROM {table} t USING (
            SELECT id, row_number() OVER (
                PARTITION BY tenant_id, student_no ORDER BY row_no NULLS LAST, id
            ) AS n FROM {table}
        ) d
        WHERE t.id = d.id AND d.n > 1;
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE upload_batches DROP COLUMN IF EXISTS meta;")

    op.execute("ALTER TABLE law_education_completions DROP CONSTRAINT IF EXISTS uq_lawedu_tenant_student_session;")
    _keep_first_per_student("law_education_completions")
    op.execute(
        "ALTER TABLE law_education_completions ADD CONSTRAINT uq_lawedu_tenant_student "
        "UNIQUE (tenant_id, student_no);"
    )

    op.execute(
        """
        ALTER TABLE tuition_records
            DROP COLUMN IF EXISTS scholarship_settled,
            DROP COLUMN IF EXISTS scholarship_confirmed,
            DROP COLUMN IF EXISTS returned_on,
            DROP COLUMN IF EXISTS refunded;
        """
    )
    op.execute("ALTER TABLE tuition_records DROP CONSTRAINT IF EXISTS uq_tuition_tenant_student_semester;")
    _keep_first_per_student("tuition_records")
    op.execute("ALTER TABLE tuition_records ADD CONSTRAINT uq_tuition_tenant_student UNIQUE (tenant_id, student_no);")
