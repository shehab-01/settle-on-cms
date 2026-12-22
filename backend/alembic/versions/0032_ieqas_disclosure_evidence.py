"""IEQAS v2.3 공시 불일치 증빙 (WO-09, wireframe screen 09).

  disclosure_evidence_files  files attached to the 불일치 소명 of one 공시 indicator and base year (the 사유 is
                             disclosure_values.mismatch_reason). Keyed by (indicator, base_year), not by the
                             disclosure_values row, so a re-imported 공시 file keeps them.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-22
"""

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE disclosure_evidence_files (
            id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            course_type  VARCHAR(20) NOT NULL DEFAULT 'degree',
            indicator    VARCHAR(20) NOT NULL,
            base_year    INTEGER NOT NULL,
            file_name    VARCHAR(300) NOT NULL,
            content_type VARCHAR(120) NOT NULL,
            size_bytes   INTEGER NOT NULL,
            sha256       VARCHAR(64) NOT NULL,
            content      BYTEA NOT NULL,
            uploaded_by  UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_disclosure_evidence_indicator CHECK (indicator IN ('lang_enrolled','dropout')),
            CONSTRAINT ck_disclosure_evidence_size_nonneg CHECK (size_bytes >= 0)
        )
    """)
    op.execute("CREATE INDEX ix_disclosure_evidence_tenant_key "
               "ON disclosure_evidence_files (tenant_id, indicator, base_year)")


def downgrade() -> None:
    op.execute("DROP TABLE disclosure_evidence_files")
