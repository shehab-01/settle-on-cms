"""정성 실적 자료 (WO-33): the texts, the files and the pictures of the 정성 지표, per 평가연도; no track.

  qualitative_texts    one per 지표: the text (a tree, ieqas/qualitative/doc.py), 해당없음 with its reason, 완료
  qualitative_files    the attached files: 별첨2 or not, 쪽수, AI 참고 허용 (only kept: nothing is sent anywhere)
  qualitative_images   the pictures inside the texts

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-30
"""

from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None

OWNER = """
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            eval_year INTEGER NOT NULL,"""
TIMES = """
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()"""
CODES = "('1-1','1-2','2-2','2-3','3-2','3-3')"


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE qualitative_texts ({OWNER}
            code VARCHAR(10) NOT NULL CONSTRAINT ck_qualitative_text_code CHECK (code IN {CODES}),
            doc JSONB NOT NULL DEFAULT '{{"type": "doc", "content": []}}'::jsonb,
            not_applicable BOOLEAN NOT NULL DEFAULT false,
            na_reason TEXT NOT NULL DEFAULT '',
            written_by VARCHAR(10) NOT NULL DEFAULT 'manual'
                CONSTRAINT ck_qualitative_text_written_by CHECK (written_by IN ('manual','ai')),
            done_at TIMESTAMPTZ,
            done_by UUID REFERENCES users(id) ON DELETE SET NULL,
            version INTEGER NOT NULL DEFAULT 0,
            updated_by UUID REFERENCES users(id) ON DELETE SET NULL,{TIMES},
            CONSTRAINT uq_qualitative_text UNIQUE (tenant_id, eval_year, code)
        )
    """)
    op.execute(f"""
        CREATE TABLE qualitative_files ({OWNER}
            code VARCHAR(10) NOT NULL CONSTRAINT ck_qualitative_file_code CHECK (code IN {CODES}),
            file_name VARCHAR(300) NOT NULL,
            content_type VARCHAR(120) NOT NULL,
            size_bytes INTEGER NOT NULL,
            sha256 VARCHAR(64) NOT NULL,
            content BYTEA NOT NULL,
            is_proof BOOLEAN NOT NULL DEFAULT true,
            report_page INTEGER CONSTRAINT ck_qualitative_file_page CHECK (report_page >= 1),
            ai_allowed BOOLEAN NOT NULL DEFAULT false,
            no_personal_data_at TIMESTAMPTZ,
            no_personal_data_by UUID REFERENCES users(id) ON DELETE SET NULL,
            uploaded_by UUID REFERENCES users(id) ON DELETE SET NULL,{TIMES},
            CONSTRAINT ck_qualitative_file_ai CHECK (NOT ai_allowed OR no_personal_data_at IS NOT NULL)
        )
    """)
    op.execute("CREATE INDEX ix_qualitative_files_tenant_year ON qualitative_files (tenant_id, eval_year, code, created_at)")
    op.execute(f"""
        CREATE TABLE qualitative_images ({OWNER}
            content_type VARCHAR(20) NOT NULL,
            width INTEGER NOT NULL,
            height INTEGER NOT NULL,
            size_bytes INTEGER NOT NULL,
            sha256 VARCHAR(64) NOT NULL,
            content BYTEA NOT NULL,
            uploaded_by UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX ix_qualitative_images_tenant_year ON qualitative_images (tenant_id, eval_year)")


def downgrade() -> None:
    for table in ("qualitative_images", "qualitative_files", "qualitative_texts"):
        op.execute(f"DROP TABLE {table}")
