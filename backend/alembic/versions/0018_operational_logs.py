"""operational_logs

Three operational-log tables:
  - complaints          (Operations 민원 이력)
  - supplement_requests (History 보완요청)
  - action_records      (History 조치내역 타임라인)

Revision ID: 0018
Revises: 0017
Create Date: 2026-07-07
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE complaints (
            id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id      UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            student_no     VARCHAR(20),
            complaint_type VARCHAR(100) NOT NULL,
            content        VARCHAR(500),
            status         VARCHAR(20) NOT NULL DEFAULT 'RECEIVED',
            received_date  DATE NOT NULL,
            created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_complaint_status
                CHECK (status IN ('RECEIVED','IN_PROGRESS','RESOLVED'))
        );
        """
    )
    op.execute("CREATE INDEX ix_complaints_tenant_date ON complaints (tenant_id, received_date);")

    op.execute(
        """
        CREATE TABLE supplement_requests (
            id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id     UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            received_date DATE NOT NULL,
            content       VARCHAR(300) NOT NULL,
            indicator     VARCHAR(50),
            deadline      DATE,
            status        VARCHAR(20) NOT NULL DEFAULT 'PENDING',
            created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_supplement_status
                CHECK (status IN ('PENDING','IN_PROGRESS','DONE'))
        );
        """
    )
    op.execute(
        "CREATE INDEX ix_supplement_tenant_date ON supplement_requests (tenant_id, received_date);"
    )

    op.execute(
        """
        CREATE TABLE action_records (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            title       VARCHAR(200) NOT NULL,
            action_date DATE NOT NULL,
            actor       VARCHAR(100),
            kind        VARCHAR(20) NOT NULL DEFAULT 'INFO',
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_action_kind
                CHECK (kind IN ('SUBMISSION','ALERT','INFO'))
        );
        """
    )
    op.execute("CREATE INDEX ix_action_tenant_date ON action_records (tenant_id, action_date);")


def downgrade() -> None:
    op.execute("DROP TABLE action_records;")
    op.execute("DROP TABLE supplement_requests;")
    op.execute("DROP TABLE complaints;")
