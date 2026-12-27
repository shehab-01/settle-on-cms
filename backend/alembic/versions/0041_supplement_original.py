"""보완 입력: 저장한 값 되돌리기 (WO-H4).

  supplement_inputs.original   the form row's value before the first entry on 보완 입력; "선택"으로 되돌리기 puts it back.
                               Empty for earlier entries too: the screen only ever offered items that were blank.

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-26
"""

from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE supplement_inputs ADD COLUMN original JSONB")


def downgrade() -> None:
    op.execute("ALTER TABLE supplement_inputs DROP COLUMN original")
