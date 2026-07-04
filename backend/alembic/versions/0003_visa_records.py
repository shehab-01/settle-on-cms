"""visa_records

Slice 04: current visa + expiry per student.

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-04
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE visa_records (
            id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id         UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            student_no        VARCHAR(20) NOT NULL,
            visa_type         VARCHAR(20),
            issue_date        DATE,
            expiry_date       DATE NOT NULL,
            extension_applied BOOLEAN NOT NULL DEFAULT false,
            extension_status  VARCHAR(30),
            appointment_at    DATE,
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_visa_tenant_student UNIQUE (tenant_id, student_no),
            CONSTRAINT fk_visa_student
                FOREIGN KEY (tenant_id, student_no)
                REFERENCES students(tenant_id, student_no) ON DELETE CASCADE
        );
        """
    )
    op.execute("CREATE INDEX ix_visa_tenant ON visa_records(tenant_id);")
    op.execute(
        "CREATE INDEX ix_visa_tenant_expiry ON visa_records(tenant_id, expiry_date);"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS visa_records;")
