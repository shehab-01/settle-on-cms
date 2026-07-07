"""attendance_records

Step 1 (upload coverage): the 8th template (출석률). Feeds future dropout
early-warning / risk scoring; no certification recalc.

Revision ID: 0009
Revises: 0008
Create Date: 2026-07-04
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE attendance_records (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            student_no      VARCHAR(20) NOT NULL,
            attendance_rate NUMERIC(5,2) NOT NULL,
            semester        VARCHAR(10),
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_attendance_tenant_student UNIQUE (tenant_id, student_no),
            CONSTRAINT fk_attendance_student
                FOREIGN KEY (tenant_id, student_no)
                REFERENCES students(tenant_id, student_no) ON DELETE CASCADE
        );
        """
    )
    op.execute("CREATE INDEX ix_attendance_tenant ON attendance_records(tenant_id);")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS attendance_records;")
