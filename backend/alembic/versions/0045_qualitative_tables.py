"""별첨1 표 입력 (WO-33, 2-1): the numbers of the A-1, B-2 and B-3 sheets, kept with the 정성 text of their 지표.

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-30
"""

from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE qualitative_texts ADD COLUMN form JSONB NOT NULL DEFAULT '{}'::jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE qualitative_texts DROP COLUMN form")
