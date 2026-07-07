"""student master enrichment

Aligns the students table to the official IEQAS 00_Student_Master:
adds 성명(영문), 국적코드(ISO), 학년, 비고. (담당교수/담당자/연락처 already existed.)
All nullable — no calc impact, roster enrichment only.

Revision ID: 0015
Revises: 0014
Create Date: 2026-07-06
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE students
            ADD COLUMN name_en          VARCHAR(100),
            ADD COLUMN nationality_code VARCHAR(3),
            ADD COLUMN grade_year       INT,
            ADD COLUMN note             VARCHAR(300);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE students
            DROP COLUMN name_en,
            DROP COLUMN nationality_code,
            DROP COLUMN grade_year,
            DROP COLUMN note;
        """
    )
