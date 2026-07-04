"""topik_scores

Slice 09: TOPIK/language records per student (numerator/denominator for the
language sub-rates).

Revision ID: 0008
Revises: 0007
Create Date: 2026-07-04
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE topik_scores (
            id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id      UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            student_no     VARCHAR(20) NOT NULL,
            applicant_type VARCHAR(20) NOT NULL,
            topik_level    INT,
            test_type      VARCHAR(20),
            test_date      DATE,
            created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_topik_applicant_type
                CHECK (applicant_type IN ('NEW','ENROLLED')),
            CONSTRAINT uq_topik_tenant_student UNIQUE (tenant_id, student_no),
            CONSTRAINT fk_topik_student
                FOREIGN KEY (tenant_id, student_no)
                REFERENCES students(tenant_id, student_no) ON DELETE CASCADE
        );
        """
    )
    op.execute("CREATE INDEX ix_topik_tenant ON topik_scores(tenant_id);")
    op.execute(
        "CREATE INDEX ix_topik_tenant_type ON topik_scores(tenant_id, applicant_type);"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS topik_scores;")
