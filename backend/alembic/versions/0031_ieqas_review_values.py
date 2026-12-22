"""IEQAS v2.3 대학 검토 값 (X-05, WO-20): the value the school writes next to the form's automatic value.

  ieqas_review_values  one per school, course, evaluation year, indicator and stage (소명 전 / 소명 후):
                       the indicator value the school's reviewer enters (서식 '대학 검토 값 (직접 기입)'),
                       shown next to SettleOn's value with 일치 여부 (TRUE). source = manual (typed on the
                       indicator screen) or workbook (read from the school's 02 workbook, WO-10).

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-22
"""

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE ieqas_review_values (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            course_type VARCHAR(20) NOT NULL DEFAULT 'degree',
            eval_year INTEGER NOT NULL,
            indicator VARCHAR(20) NOT NULL,
            stage VARCHAR(10) NOT NULL,
            value NUMERIC(9, 2) NOT NULL,
            source VARCHAR(20) NOT NULL DEFAULT 'manual',
            note TEXT,
            updated_by UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_review_value UNIQUE (tenant_id, course_type, eval_year, indicator, stage),
            CONSTRAINT ck_review_indicator
                CHECK (indicator IN ('illegal_stay','dropout','tuition','law_edu','lang_new','lang_enrolled')),
            CONSTRAINT ck_review_stage CHECK (stage IN ('before','after')),
            CONSTRAINT ck_review_source CHECK (source IN ('manual','workbook'))
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE ieqas_review_values")
