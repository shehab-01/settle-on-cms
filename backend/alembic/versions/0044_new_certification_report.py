"""The 신규인증 report (WO-33): its track in the report tables, and whether its 정성 parts were unfinished.

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-30
"""

from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None

TABLES = {"report_files": "ck_report_file_track", "report_inputs": "ck_report_input_track"}


def _tracks(tracks: str) -> None:
    for table, name in TABLES.items():
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {name}")
        op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} CHECK (track IN ({tracks}))")


def upgrade() -> None:
    _tracks("'new','monitoring','survey'")
    op.execute("ALTER TABLE report_files ADD COLUMN unfinished BOOLEAN NOT NULL DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE report_files DROP COLUMN unfinished")
    for table in TABLES:
        op.execute(f"DELETE FROM {table} WHERE track = 'new'")
    _tracks("'monitoring','survey'")
