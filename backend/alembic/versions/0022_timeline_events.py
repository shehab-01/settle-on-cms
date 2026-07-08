"""timeline_events

홈 업무 타임라인 go-live:
  - tenant_events: user-entered calendar items (staff meetings, internal
    deadlines) shown on the home timeline; simple per-tenant CRUD.
  - compliance_milestones: GLOBAL annual IEQAS cycle dates (재적 기준일,
    산정기간 종료, 모니터링 제출 …) — data rows per the rule-engine-first
    principle, so an MOE 공고 change is a row edit, not a deploy. month/day
    recur every year; effective_year versions them like indicator_thresholds.

Revision ID: 0022
Revises: 0021
Create Date: 2026-07-08
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE tenant_events (
            id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id  UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            event_date DATE NOT NULL,
            title      VARCHAR(200) NOT NULL,
            href       VARCHAR(200),
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )
    op.execute(
        "CREATE INDEX ix_tenant_events_tenant_date ON tenant_events(tenant_id, event_date);"
    )

    op.execute(
        """
        CREATE TABLE compliance_milestones (
            id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            month          INT NOT NULL,
            day            INT NOT NULL,
            label          VARCHAR(200) NOT NULL,
            href           VARCHAR(200),
            note           VARCHAR(300),
            effective_year INT NOT NULL,
            CONSTRAINT ck_milestone_month CHECK (month BETWEEN 1 AND 12),
            CONSTRAINT ck_milestone_day CHECK (day BETWEEN 1 AND 31),
            CONSTRAINT uq_compliance_milestones UNIQUE (month, day, label, effective_year)
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS compliance_milestones;")
    op.execute("DROP TABLE IF EXISTS tenant_events;")
