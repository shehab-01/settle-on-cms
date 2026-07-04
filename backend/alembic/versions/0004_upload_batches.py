"""upload_batches

Slice 05: one row per confirmed Excel upload (feeds 업로드 이력).

Revision ID: 0004
Revises: 0003
Create Date: 2026-07-04
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE upload_batches (
            id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id     UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            template_code VARCHAR(40) NOT NULL,
            uploader      VARCHAR(100),
            total_count   INT NOT NULL DEFAULT 0,
            success_count INT NOT NULL DEFAULT 0,
            error_count   INT NOT NULL DEFAULT 0,
            uploaded_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )
    op.execute(
        "CREATE INDEX ix_upload_batches_tenant_uploaded "
        "ON upload_batches(tenant_id, uploaded_at);"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS upload_batches;")
