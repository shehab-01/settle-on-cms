"""law_education_sessions + completion session link

Aligns to the official IEQAS 한국법령교육 운영현황/이수자명단 (sheets 03/04):
- law_education_sessions: one row per 차수 (session), with 필수주제 포함여부.
- law_education_completions.session_no: links a completion to its session.

Per 편람, a completion only counts toward the rate if its session included the
mandatory topics (성폭력·성매매·가정폭력). Legacy completions (session_no NULL)
still count.

Revision ID: 0014
Revises: 0013
Create Date: 2026-07-06
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE law_education_sessions (
            id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id          UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            session_no         VARCHAR(20) NOT NULL,
            education_date     DATE,
            hours              INT,
            topic              VARCHAR(300),
            mandatory_included BOOLEAN NOT NULL DEFAULT true,
            instructor         VARCHAR(100),
            created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_lawsession_tenant_session UNIQUE (tenant_id, session_no)
        );
        """
    )
    op.execute("CREATE INDEX ix_lawsession_tenant ON law_education_sessions (tenant_id);")
    op.execute("ALTER TABLE law_education_completions ADD COLUMN session_no VARCHAR(20);")


def downgrade() -> None:
    op.execute("ALTER TABLE law_education_completions DROP COLUMN session_no;")
    op.execute("DROP TABLE law_education_sessions;")
