"""Automatic backup before a data reset (WO §7 위험 구역: 재인증 후 초기화 + 감사 로그 + 자동 백업).

  tenant_backups  a gzip JSON snapshot of every row a reset deletes (students and their form rows, v2.3 inputs,
                  소명, 증빙 files, 공시, results), taken in the same transaction as the reset. Downloadable by the
                  school admin; kept until the school is deleted.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-22
"""

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE tenant_backups (
            id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            reason       VARCHAR(20) NOT NULL DEFAULT 'reset',
            table_counts JSONB NOT NULL DEFAULT '{}'::jsonb,
            size_bytes   INTEGER NOT NULL,
            sha256       VARCHAR(64) NOT NULL,
            content      BYTEA NOT NULL,
            created_by   UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_tenant_backup_reason CHECK (reason IN ('reset'))
        )
    """)
    op.execute("CREATE INDEX ix_tenant_backups_tenant ON tenant_backups (tenant_id, created_at)")


def downgrade() -> None:
    op.execute("DROP TABLE tenant_backups")
