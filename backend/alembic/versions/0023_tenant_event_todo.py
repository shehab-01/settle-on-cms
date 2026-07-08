"""tenant_event_todo

Turn tenant_events into a to-do (Google Tasks style) for the /calendar board:
  - done      : completion checkbox
  - done_at   : when it was marked done (audit / sort)
  - note      : optional longer description

Shared per tenant (any office member can toggle/edit); created_by kept for
attribution.

Revision ID: 0023
Revises: 0022
Create Date: 2026-07-08
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE tenant_events ADD COLUMN done BOOLEAN NOT NULL DEFAULT false;"
    )
    op.execute("ALTER TABLE tenant_events ADD COLUMN done_at TIMESTAMPTZ;")
    op.execute("ALTER TABLE tenant_events ADD COLUMN note VARCHAR(500);")


def downgrade() -> None:
    op.execute("ALTER TABLE tenant_events DROP COLUMN IF EXISTS note;")
    op.execute("ALTER TABLE tenant_events DROP COLUMN IF EXISTS done_at;")
    op.execute("ALTER TABLE tenant_events DROP COLUMN IF EXISTS done;")
