"""직전 업로드 되돌리기 (WO-U5; the CEO's answer 6 of 2026-12-24).

  upload_undos        what the last confirmed upload of a school's 평가연도 replaced: one row per school and year,
                      overwritten by the next upload and removed by an undo (gzip JSON, api/services/ieqas_undo.py)
  supplement_inputs   + hidden: a typed value (or the 소명 of a form row) whose row went away with an undo; kept, not
                      used, and put back when an upload brings the row again
  exemption_records   status may be 'hidden': a 소명 whose student left the roster with an undo ("대상 아님")

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-24
"""

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE upload_undos (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            eval_year   INTEGER NOT NULL,
            batch_id    UUID NOT NULL REFERENCES upload_batches(id) ON DELETE CASCADE,
            form        VARCHAR(2) NOT NULL,
            content     BYTEA NOT NULL,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_upload_undo_tenant_year UNIQUE (tenant_id, eval_year)
        )
    """)
    op.execute("CREATE INDEX ix_upload_undos_batch ON upload_undos (batch_id)")
    op.execute("ALTER TABLE supplement_inputs ADD COLUMN hidden BOOLEAN NOT NULL DEFAULT false")
    op.execute("ALTER TABLE exemption_records DROP CONSTRAINT ck_exemption_status")
    op.execute("ALTER TABLE exemption_records ADD CONSTRAINT ck_exemption_status "
               "CHECK (status IN ('claimed', 'rejected', 'hidden'))")


def downgrade() -> None:
    # the older code would count what is hidden here, so it goes; the audit log keeps what was typed
    op.execute("DELETE FROM exemption_records WHERE status = 'hidden'")
    op.execute("DELETE FROM supplement_inputs WHERE hidden")
    op.execute("ALTER TABLE exemption_records DROP CONSTRAINT ck_exemption_status")
    op.execute("ALTER TABLE exemption_records ADD CONSTRAINT ck_exemption_status "
               "CHECK (status IN ('claimed', 'rejected'))")
    op.execute("ALTER TABLE supplement_inputs DROP COLUMN hidden")
    op.execute("DROP TABLE upload_undos")
