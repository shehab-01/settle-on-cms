"""dropout_records

Slice 06: dropped-out students (dropout indicator numerator).

Revision ID: 0005
Revises: 0004
Create Date: 2026-07-04
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE dropout_records (
            id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            student_no   VARCHAR(20) NOT NULL,
            dropout_date DATE NOT NULL,
            dropout_type VARCHAR(30),
            reason       VARCHAR(200),
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_dropout_tenant_student UNIQUE (tenant_id, student_no),
            CONSTRAINT fk_dropout_student
                FOREIGN KEY (tenant_id, student_no)
                REFERENCES students(tenant_id, student_no) ON DELETE CASCADE
        );
        """
    )
    op.execute("CREATE INDEX ix_dropout_tenant ON dropout_records(tenant_id);")
    op.execute(
        "CREATE INDEX ix_dropout_tenant_date ON dropout_records(tenant_id, dropout_date);"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS dropout_records;")
