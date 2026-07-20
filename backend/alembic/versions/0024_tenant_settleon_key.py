"""tenant settleon_key: stable mapping key from SettleOn -> CMS tenant.

Adds a nullable, UNIQUE column `settleon_key` to `tenants`. This is the shared
identifier the SettleOn-minted IEQAS token carries (claim `tkey`) and that the
CMS resolves to a local tenant row. Nullable so existing rows aren't forced to
have one immediately; UNIQUE so two schools can't collide on the same key.

Revision ID: 0024
Revises: 0023
Create Date: (Phase 1 — SettleOn/CMS merge)
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE tenants ADD COLUMN IF NOT EXISTS settleon_key VARCHAR(50)"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_tenants_settleon_key "
        "ON tenants (settleon_key)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_tenants_settleon_key")
    op.execute("ALTER TABLE tenants DROP COLUMN IF EXISTS settleon_key")
