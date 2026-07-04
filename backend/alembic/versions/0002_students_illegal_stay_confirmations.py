"""students + illegal_stay_confirmations

Slice 03: the first two domain tables. Explicit SQL for fidelity (composite FK,
named constraints) matching models/domain.py.

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-04
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE students (
            id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id         UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            student_no        VARCHAR(20)  NOT NULL,
            name              VARCHAR(100) NOT NULL,
            nationality       VARCHAR(50),
            birth_date        DATE,
            admission_ym      VARCHAR(7),
            department        VARCHAR(100),
            major             VARCHAR(100),
            degree_program    VARCHAR(20),
            academic_status   VARCHAR(20) NOT NULL DEFAULT 'ENROLLED',
            advisor_professor VARCHAR(100),
            staff_manager     VARCHAR(100),
            visa_type         VARCHAR(20),
            email             VARCHAR(255),
            phone             VARCHAR(50),
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_students_degree
                CHECK (degree_program IS NULL OR
                       degree_program IN ('UNDERGRAD','MASTERS','DOCTORAL')),
            CONSTRAINT ck_students_status
                CHECK (academic_status IN
                       ('ENROLLED','LEAVE','GRADUATED','EXPELLED')),
            CONSTRAINT uq_students_tenant_no UNIQUE (tenant_id, student_no)
        );
        """
    )
    op.execute("CREATE INDEX ix_students_tenant ON students(tenant_id);")
    op.execute(
        "CREATE INDEX ix_students_tenant_status "
        "ON students(tenant_id, academic_status);"
    )

    op.execute(
        """
        CREATE TABLE illegal_stay_confirmations (
            id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id      UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            student_no     VARCHAR(20) NOT NULL,
            confirmed_date DATE        NOT NULL,
            reason         VARCHAR(200),
            source         VARCHAR(100),
            created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_illegal_conf_tenant_student
                UNIQUE (tenant_id, student_no),
            CONSTRAINT fk_illegal_conf_student
                FOREIGN KEY (tenant_id, student_no)
                REFERENCES students(tenant_id, student_no) ON DELETE CASCADE
        );
        """
    )
    op.execute(
        "CREATE INDEX ix_illegal_conf_tenant "
        "ON illegal_stay_confirmations(tenant_id);"
    )
    op.execute(
        "CREATE INDEX ix_illegal_conf_tenant_date "
        "ON illegal_stay_confirmations(tenant_id, confirmed_date);"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS illegal_stay_confirmations;")
    op.execute("DROP TABLE IF EXISTS students;")
