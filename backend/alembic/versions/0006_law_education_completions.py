"""law_education_completions

Slice 07: Korean-law education completions (numerator = completed).

Revision ID: 0006
Revises: 0005
Create Date: 2026-07-04
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE law_education_completions (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            student_no      VARCHAR(20) NOT NULL,
            completed       BOOLEAN NOT NULL DEFAULT false,
            education_date  DATE,
            education_hours INT,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_lawedu_tenant_student UNIQUE (tenant_id, student_no),
            CONSTRAINT fk_lawedu_student
                FOREIGN KEY (tenant_id, student_no)
                REFERENCES students(tenant_id, student_no) ON DELETE CASCADE
        );
        """
    )
    op.execute("CREATE INDEX ix_lawedu_tenant ON law_education_completions(tenant_id);")
    op.execute(
        "CREATE INDEX ix_lawedu_tenant_completed "
        "ON law_education_completions(tenant_id, completed);"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS law_education_completions;")
