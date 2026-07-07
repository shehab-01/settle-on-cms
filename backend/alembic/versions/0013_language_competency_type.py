"""language competency_type + recognized_level

Aligns topik_scores to the official IEQAS 공인언어능력 산출표 (sheet 11):
TOPIK is no longer the only accepted proof. Adds
- competency_type (TOPIK | KIIP | SEJONG | TOEFL | LANG_PROG)
- recognized_level (인정등급/이수단계, e.g. "5단계", "TOEFL 530") for non-TOPIK rows.

Existing rows default to competency_type='TOPIK'. topik_level stays for TOPIK.

Revision ID: 0013
Revises: 0012
Create Date: 2026-07-06
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE topik_scores
            ADD COLUMN competency_type  VARCHAR(20) NOT NULL DEFAULT 'TOPIK',
            ADD COLUMN recognized_level VARCHAR(30);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE topik_scores
            DROP COLUMN competency_type,
            DROP COLUMN recognized_level;
        """
    )
