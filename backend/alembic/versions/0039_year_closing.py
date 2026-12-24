"""연도 마감 (WO-U7, Y3, Y4, R2; year management stage 4; the CEO's answers 4, 5 and 7 of 2026-12-24).

  year_closings        one row per 마감 차수 of a school's 평가연도: the year's data, results and rules as they were when
                       it was closed, who closed it, and who reopened it and why. A year is closed (read-only) while its
                       newest row has no reopened_at. Rows are never deleted: closing again adds the next 차수.
  year_closing_files   the 증빙 files of closed years, each content once per school (a 차수 names them by sha256)

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-24
"""

from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE year_closings (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            eval_year       INTEGER NOT NULL,
            round           INTEGER NOT NULL,
            summary         JSONB NOT NULL,
            frozen          JSONB NOT NULL,
            content         BYTEA NOT NULL,
            size_bytes      INTEGER NOT NULL,
            sha256          VARCHAR(64) NOT NULL,
            closed_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            closed_by       UUID REFERENCES users(id) ON DELETE SET NULL,
            reopened_at     TIMESTAMPTZ,
            reopened_by     UUID REFERENCES users(id) ON DELETE SET NULL,
            reopen_reason   TEXT,
            CONSTRAINT uq_year_closing_round UNIQUE (tenant_id, eval_year, round),
            CONSTRAINT ck_year_closing_reopened CHECK (reopened_at IS NULL OR reopen_reason IS NOT NULL)
        )
    """)
    op.execute("CREATE UNIQUE INDEX uq_year_closing_closed ON year_closings (tenant_id, eval_year) "
               "WHERE reopened_at IS NULL")
    op.execute("""
        CREATE TABLE year_closing_files (
            tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            sha256      VARCHAR(64) NOT NULL,
            content     BYTEA NOT NULL,
            PRIMARY KEY (tenant_id, sha256)
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE year_closing_files")
    op.execute("DROP TABLE year_closings")
