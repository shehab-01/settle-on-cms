"""drop refresh_tokens (Phase 2 — CMS Google/session auth removed).

The refresh_tokens table backed the CMS's own refresh-token rotation, used only by
the deleted routers/auth.py. Identity now comes solely from the IEQAS external token
(stateless, no server-side refresh). users.google_sub is DELIBERATELY LEFT INTACT —
it stores the SettleOn sub for the IEQAS JIT-upsert.

Revision ID: 0025
Revises: 0024
Create Date: (Phase 2 — SettleOn/CMS merge)
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS refresh_tokens;")


def downgrade() -> None:
    op.execute(
        """
        CREATE TABLE refresh_tokens (
            id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            jti        UUID NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )
    op.execute("CREATE INDEX ix_refresh_tokens_user ON refresh_tokens (user_id);")
