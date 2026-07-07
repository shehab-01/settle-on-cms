"""illegal_stay confirmed + notified flags

Aligns the illegal-stay table to the official IEQAS 산출표 (sheet 01):
- confirmed (불법체류확정여부): only 확정 rows count in the numerator.
- notified  (출입국기관통보여부): evidence metadata, does not affect the calc.

Existing rows default to confirmed=true (they were all treated as confirmed).

Revision ID: 0011
Revises: 0010
Create Date: 2026-07-06
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE illegal_stay_confirmations
            ADD COLUMN confirmed BOOLEAN NOT NULL DEFAULT true,
            ADD COLUMN notified  BOOLEAN;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE illegal_stay_confirmations
            DROP COLUMN confirmed,
            DROP COLUMN notified;
        """
    )
