"""보완 입력 values kept by 학번, and 어학연수 수료일 of a 소명 (the CEO's answers of 2026-12-24).

  supplement_inputs   what the school typed on 보완 입력, next to the form row it was written into: tells how many
                      typed values a new upload would replace (and lets an undo keep them, WO-U5)
  exemption_records   + completed_on (NULL = not entered; only the 자체평가 code of 신입 uses it)

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-24
"""

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE exemption_records ADD COLUMN completed_on DATE")
    op.execute("""
        CREATE TABLE supplement_inputs (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            eval_year   INTEGER NOT NULL,
            source      VARCHAR(2) NOT NULL,
            field       VARCHAR(40) NOT NULL,
            student_no  VARCHAR(20),
            semester    VARCHAR(10),
            program_id  VARCHAR(20),
            value       JSONB NOT NULL,
            updated_by  UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_supplement_input UNIQUE NULLS NOT DISTINCT
                (tenant_id, source, field, student_no, semester, program_id, eval_year)
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE supplement_inputs")
    op.execute("ALTER TABLE exemption_records DROP COLUMN completed_on")
