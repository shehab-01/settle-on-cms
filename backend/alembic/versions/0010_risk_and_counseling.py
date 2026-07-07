"""risk_rules + counseling_records

Deterministic risk scoring config (DB-driven) + counseling log.

Revision ID: 0010
Revises: 0009
Create Date: 2026-07-04
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE risk_rules (
            id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            kind           VARCHAR(10) NOT NULL,   -- SIGNAL | LEVEL
            code           VARCHAR(30) NOT NULL,
            value          INT NOT NULL,
            effective_year INT NOT NULL,
            note           VARCHAR(200),
            created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_risk_rules UNIQUE (kind, code, effective_year)
        );
        """
    )
    op.execute(
        """
        CREATE TABLE counseling_records (
            id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            student_no   VARCHAR(20) NOT NULL,
            counsel_date DATE NOT NULL,
            counsel_type VARCHAR(50),
            memo         VARCHAR(500),
            counselor    VARCHAR(100),
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT fk_counsel_student
                FOREIGN KEY (tenant_id, student_no)
                REFERENCES students(tenant_id, student_no) ON DELETE CASCADE
        );
        """
    )
    op.execute("CREATE INDEX ix_counsel_tenant ON counseling_records(tenant_id);")
    op.execute(
        "CREATE INDEX ix_counsel_tenant_student "
        "ON counseling_records(tenant_id, student_no);"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS counseling_records;")
    op.execute("DROP TABLE IF EXISTS risk_rules;")
