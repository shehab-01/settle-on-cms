"""정량지표 보고서 (WO-21~29).

  report_files     every report that was made, with its file, so it can be downloaded again
  report_inputs    the texts the staff write into a report, per 평가연도 and track (제정(규정제출))
  tenants.campus   본교/분교 on the cover

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-28
"""

from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE tenants ADD COLUMN campus VARCHAR(10) NOT NULL DEFAULT 'main'
            CONSTRAINT ck_tenants_campus CHECK (campus IN ('main','branch'))
    """)
    op.execute("""
        CREATE TABLE report_files (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            eval_year INTEGER NOT NULL,
            track VARCHAR(20) NOT NULL CONSTRAINT ck_report_file_track CHECK (track IN ('monitoring','survey')),
            is_draft BOOLEAN NOT NULL,
            with_cover BOOLEAN NOT NULL,
            closing_id UUID REFERENCES year_closings(id) ON DELETE SET NULL,
            rule_year INTEGER NOT NULL,
            file_name VARCHAR(300) NOT NULL,
            content BYTEA NOT NULL,
            size_bytes INTEGER NOT NULL,
            sha256 VARCHAR(64) NOT NULL,
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX ix_report_files_tenant_year ON report_files (tenant_id, eval_year, track, created_at)")
    op.execute("""
        CREATE TABLE report_inputs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            eval_year INTEGER NOT NULL,
            track VARCHAR(20) NOT NULL CONSTRAINT ck_report_input_track CHECK (track IN ('monitoring','survey')),
            field VARCHAR(40) NOT NULL,
            value TEXT NOT NULL,
            updated_by UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_report_input UNIQUE (tenant_id, eval_year, track, field)
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE report_inputs")
    op.execute("DROP TABLE report_files")
    op.execute("ALTER TABLE tenants DROP COLUMN campus")
