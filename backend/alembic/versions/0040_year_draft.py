"""새 연도 초안 (WO-Y6–Y10; year management stage 5).

  tenant_years.state      'draft' = 초안(확인용): the next 평가연도, prepared before it becomes the current one. Empty for
                          every other year. At most one per school.
  tenant_backups.reason   also 'draft': the copy taken before a 초안 is deleted

A year later than the school's current one could only be left behind by changing 현재 평가연도 by hand; the nearest one
becomes the school's 초안.

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-24
"""

from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE tenant_years ADD COLUMN state VARCHAR(10), "
               "ADD CONSTRAINT ck_tenant_year_state CHECK (state = 'draft')")
    op.execute("""
        UPDATE tenant_years y SET state = 'draft' FROM tenants t
        WHERE t.id = y.tenant_id AND y.eval_year = (
            SELECT min(n.eval_year) FROM tenant_years n WHERE n.tenant_id = t.id AND n.eval_year > t.eval_year)
    """)
    op.execute("CREATE UNIQUE INDEX uq_tenant_year_draft ON tenant_years (tenant_id) WHERE state = 'draft'")
    op.execute("ALTER TABLE tenant_backups DROP CONSTRAINT ck_tenant_backup_reason, "
               "ADD CONSTRAINT ck_tenant_backup_reason CHECK (reason IN ('reset', 'draft'))")


def downgrade() -> None:
    op.execute("UPDATE tenant_backups SET reason = 'reset' WHERE reason = 'draft'")
    op.execute("ALTER TABLE tenant_backups DROP CONSTRAINT ck_tenant_backup_reason, "
               "ADD CONSTRAINT ck_tenant_backup_reason CHECK (reason IN ('reset'))")
    op.execute("ALTER TABLE tenant_years DROP COLUMN state")
