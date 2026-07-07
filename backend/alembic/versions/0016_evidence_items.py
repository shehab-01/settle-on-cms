"""evidence_items

증빙자료 관리대장 (official sheet 15) — evidence documents + 3-stage 제출 상태.
Feeds Operations 증빙자료 and History 제출자료.

Revision ID: 0016
Revises: 0015
Create Date: 2026-07-06
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE evidence_items (
            id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id     UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            indicator     VARCHAR(50) NOT NULL,
            title         VARCHAR(200) NOT NULL,
            related_sheet VARCHAR(10),
            status        VARCHAR(20) NOT NULL DEFAULT 'MISSING',
            manager       VARCHAR(100),
            version       VARCHAR(10),
            last_modified DATE,
            sort_order    INT NOT NULL DEFAULT 0,
            created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_evidence_status
                CHECK (status IN ('MISSING','DRAFTING','REVIEWED','SUBMITTED'))
        );
        """
    )
    op.execute("CREATE INDEX ix_evidence_tenant_sort ON evidence_items (tenant_id, sort_order);")


def downgrade() -> None:
    op.execute("DROP TABLE evidence_items;")
