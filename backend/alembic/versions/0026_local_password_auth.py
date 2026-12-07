"""local password auth (standalone CMS; SettleOn cookie-share removed).

The CMS no longer trusts an identity minted by SettleOn. It signs people in itself
with email + password, onboarding them by emailed invite links.

  users:
    + password_hash, password_changed_at, failed_login_count, locked_until
    status 'pending' (old approval queue) -> 'invited' (invite sent, no password yet)
    - google_sub   (held the SettleOn/Google subject; no longer used)
  tenants:
    - settleon_key (SettleOn tenant mapping; the URL slug is now tenants.slug)
  + auth_tokens  (hashed one-time invite / password-reset links)

Existing users keep their rows but have no password: an admin re-sends their
invite, or they use "비밀번호 찾기" (forgot password) to set one.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-07
"""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- users: password auth columns ----------------------------------------
    op.execute("ALTER TABLE users ADD COLUMN password_hash VARCHAR(255);")
    op.execute("ALTER TABLE users ADD COLUMN password_changed_at TIMESTAMPTZ;")
    op.execute(
        "ALTER TABLE users ADD COLUMN failed_login_count INTEGER NOT NULL DEFAULT 0;"
    )
    op.execute("ALTER TABLE users ADD COLUMN locked_until TIMESTAMPTZ;")

    # --- users.status: pending -> invited --------------------------------------
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_status;")
    op.execute("UPDATE users SET status = 'invited' WHERE status = 'pending';")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_status "
        "CHECK (status IN ('invited','active','inactive'));"
    )
    op.execute("ALTER TABLE users ALTER COLUMN status SET DEFAULT 'invited';")

    # --- drop the SettleOn identity mapping ------------------------------------
    op.execute("DROP INDEX IF EXISTS ix_users_google_sub;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS google_sub;")
    op.execute("DROP INDEX IF EXISTS uq_tenants_settleon_key;")
    op.execute("ALTER TABLE tenants DROP COLUMN IF EXISTS settleon_key;")

    # --- one-time email links ----------------------------------------------------
    op.execute(
        """
        CREATE TABLE auth_tokens (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            purpose     VARCHAR(20) NOT NULL,
            token_hash  VARCHAR(64) NOT NULL UNIQUE,
            expires_at  TIMESTAMPTZ NOT NULL,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_auth_tokens_purpose CHECK (purpose IN ('invite','reset'))
        );
        """
    )
    op.execute("CREATE INDEX ix_auth_tokens_user_id ON auth_tokens (user_id);")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS auth_tokens;")

    op.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS settleon_key VARCHAR(50);")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_tenants_settleon_key ON tenants (settleon_key);"
    )
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS google_sub VARCHAR(255);")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_google_sub ON users (google_sub);"
    )

    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_status;")
    op.execute("UPDATE users SET status = 'pending' WHERE status = 'invited';")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_status "
        "CHECK (status IN ('pending','active','inactive'));"
    )
    op.execute("ALTER TABLE users ALTER COLUMN status SET DEFAULT 'pending';")

    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS locked_until;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS failed_login_count;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS password_changed_at;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS password_hash;")
