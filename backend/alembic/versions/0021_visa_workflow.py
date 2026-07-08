"""visa_workflow

Visa workflow slice (비자 관리 go-live):
  - visa_records: extension apply date + appointment reason/org (extension_applied,
    extension_status, appointment_at existed since 0003 but were never written)
  - visa_change_requests: 비자 변경 예정 (D-2→D-10 …) workflow rows; also feeds
    the 전환 흐름 chart on the visa dashboard

Revision ID: 0021
Revises: 0020
Create Date: 2026-07-07
"""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE visa_records ADD COLUMN extension_apply_date DATE;")
    op.execute("ALTER TABLE visa_records ADD COLUMN appointment_reason VARCHAR(100);")
    op.execute("ALTER TABLE visa_records ADD COLUMN appointment_org VARCHAR(100);")

    op.execute(
        """
        CREATE TABLE visa_change_requests (
            id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            student_no   VARCHAR(20) NOT NULL,
            from_visa    VARCHAR(20),
            to_visa      VARCHAR(20) NOT NULL,
            planned_date DATE,
            status       VARCHAR(20) NOT NULL DEFAULT 'PREPARING',
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_visa_change_status
                CHECK (status IN ('PREPARING','SUBMITTED','APPROVED','REJECTED')),
            CONSTRAINT fk_visa_change_student
                FOREIGN KEY (tenant_id, student_no)
                REFERENCES students(tenant_id, student_no) ON DELETE CASCADE
        );
        """
    )
    op.execute("CREATE INDEX ix_visa_change_tenant ON visa_change_requests(tenant_id);")
    op.execute(
        "CREATE INDEX ix_visa_change_tenant_date ON visa_change_requests(tenant_id, planned_date);"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS visa_change_requests;")
    op.execute("ALTER TABLE visa_records DROP COLUMN IF EXISTS appointment_org;")
    op.execute("ALTER TABLE visa_records DROP COLUMN IF EXISTS appointment_reason;")
    op.execute("ALTER TABLE visa_records DROP COLUMN IF EXISTS extension_apply_date;")
