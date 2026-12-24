"""소명 사유 and 메모 of 등록금 and 법령교육 (WO v2.3 revision 4: WO-V2, WO-V3; decision #129).

  tuition_records, law_education_completions  + claim_reason (ieqas.domain.ROW_CLAIM_REASONS; NULL = 미입력),
                                              + claim_memo
  exemption_records                           indicator may be 'law_edu': a 법령교육 소명 of a student without a
                                              form (7) row (입학 전 이수, 사회통합프로그램, 조기적응프로그램)

Existing 소명 keep counting; their 사유 shows as 미입력.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-24
"""

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None

_TABLES = ("tuition_records", "law_education_completions")


def _indicators(values: str) -> None:
    op.execute("ALTER TABLE exemption_records DROP CONSTRAINT ck_exemption_indicator")
    op.execute(f"ALTER TABLE exemption_records ADD CONSTRAINT ck_exemption_indicator CHECK (indicator IN ({values}))")


def upgrade() -> None:
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ADD COLUMN claim_reason INTEGER, ADD COLUMN claim_memo TEXT")
    _indicators("'lang_new', 'lang_enrolled', 'dropout', 'law_edu'")


def downgrade() -> None:
    op.execute("DELETE FROM exemption_records WHERE indicator = 'law_edu'")
    _indicators("'lang_new', 'lang_enrolled', 'dropout'")
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} DROP COLUMN claim_reason, DROP COLUMN claim_memo")
