"""사전평가 점수 of a 언어 소명, and who uploaded a 공시 file (WO v2.3 revision 7: WO-R4, R9; decision #131).

  exemption_records   + pretest_score (NULL = not entered; only the 사회통합프로그램·사전평가 code uses it)
  disclosure_imports  + uploader ('' for the files imported before)

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-24
"""

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE exemption_records ADD COLUMN pretest_score NUMERIC(5, 2)")
    op.execute("ALTER TABLE disclosure_imports ADD COLUMN uploader VARCHAR(100) NOT NULL DEFAULT ''")


def downgrade() -> None:
    op.execute("ALTER TABLE disclosure_imports DROP COLUMN uploader")
    op.execute("ALTER TABLE exemption_records DROP COLUMN pretest_score")
