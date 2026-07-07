"""tuition registered flag

Aligns the tuition table to the official IEQAS 산출표 (sheet 02):
- registered (등록여부): 미납 students are excluded from the burden average
  (편람: 미납자 우선 제외 / SUMIF "등록" 조건).

Existing rows default to registered=true (they were all counted before).

Revision ID: 0012
Revises: 0011
Create Date: 2026-07-06
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE tuition_records
            ADD COLUMN registered BOOLEAN NOT NULL DEFAULT true;
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE tuition_records DROP COLUMN registered;")
