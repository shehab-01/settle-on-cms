"""user_google_auth

Adds Google OAuth binding + refresh-token rotation storage:
  - users.google_sub (unique, nullable — set on first Google login; email is the invite key)
  - refresh_tokens table (one row per issued refresh token; rotation + reuse detection)

Revision ID: 0017
Revises: 0016
Create Date: 2026-07-07
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN google_sub VARCHAR(255);")
    # Unique index on a nullable column: Postgres allows multiple NULLs, so
    # un-bound users don't collide while bound google_sub stays unique.
    op.execute("CREATE UNIQUE INDEX ix_users_google_sub ON users (google_sub);")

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


def downgrade() -> None:
    op.execute("DROP TABLE refresh_tokens;")
    op.execute("DROP INDEX IF EXISTS ix_users_google_sub;")
    op.execute("ALTER TABLE users DROP COLUMN google_sub;")
