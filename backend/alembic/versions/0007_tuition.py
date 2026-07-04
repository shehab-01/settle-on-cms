"""tuition: tenants.domestic_avg_net_tuition + tuition_records

Slice 08.

Revision ID: 0007
Revises: 0006
Create Date: 2026-07-04
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE tenants ADD COLUMN domestic_avg_net_tuition NUMERIC(12,2);"
    )
    op.execute(
        """
        CREATE TABLE tuition_records (
            id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            student_no   VARCHAR(20) NOT NULL,
            tuition_paid NUMERIC(12,2) NOT NULL,
            scholarship  NUMERIC(12,2) NOT NULL DEFAULT 0,
            semester     VARCHAR(10),
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_tuition_tenant_student UNIQUE (tenant_id, student_no),
            CONSTRAINT fk_tuition_student
                FOREIGN KEY (tenant_id, student_no)
                REFERENCES students(tenant_id, student_no) ON DELETE CASCADE
        );
        """
    )
    op.execute("CREATE INDEX ix_tuition_tenant ON tuition_records(tenant_id);")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS tuition_records;")
    op.execute("ALTER TABLE tenants DROP COLUMN IF EXISTS domestic_avg_net_tuition;")
