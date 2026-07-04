"""foundation + rule engine

Slice 01: tenants, users, audit_logs + indicators, indicator_thresholds,
risk_status_rules, indicator_results.

Written as explicit SQL so PG16 features (UNIQUE ... NULLS NOT DISTINCT) and all
CHECK constraints land exactly. Requires PostgreSQL 15+ (project is on 16).
gen_random_uuid() is built into PG13+ — no extension needed.

Revision ID: 0001
Revises:
Create Date: 2026-07-04
"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ------------------------------------------------------------------ #
    # Foundation
    # ------------------------------------------------------------------ #
    op.execute(
        """
        CREATE TABLE tenants (
            id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            slug                 VARCHAR(50)  NOT NULL UNIQUE,
            name                 VARCHAR(200) NOT NULL,
            school_type          VARCHAR(20)  NOT NULL,
            certification_status VARCHAR(20)  NOT NULL,
            region               VARCHAR(20)  NOT NULL,
            enrollment_count     INT          NOT NULL,
            created_at           TIMESTAMPTZ  NOT NULL DEFAULT now(),
            updated_at           TIMESTAMPTZ  NOT NULL DEFAULT now(),
            CONSTRAINT ck_tenants_school_type
                CHECK (school_type IN ('4YEAR','COLLEGE','GRAD_SCHOOL')),
            CONSTRAINT ck_tenants_cert_status
                CHECK (certification_status IN ('CERTIFIED','NOT_CERTIFIED')),
            CONSTRAINT ck_tenants_region
                CHECK (region IN ('METRO','NON_METRO')),
            CONSTRAINT ck_tenants_enrollment_nonneg
                CHECK (enrollment_count >= 0)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE users (
            id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id     UUID REFERENCES tenants(id) ON DELETE RESTRICT,
            email         VARCHAR(255) NOT NULL UNIQUE,
            name          VARCHAR(100),
            role          VARCHAR(30)  NOT NULL,
            status        VARCHAR(20)  NOT NULL DEFAULT 'pending',
            last_login_at TIMESTAMPTZ,
            created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
            updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
            CONSTRAINT ck_users_role
                CHECK (role IN ('super_admin','admin','international_office_member')),
            CONSTRAINT ck_users_status
                CHECK (status IN ('pending','active','inactive'))
        );
        """
    )
    op.execute("CREATE INDEX ix_users_tenant_id ON users(tenant_id);")

    op.execute(
        """
        CREATE TABLE audit_logs (
            id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id     UUID REFERENCES tenants(id) ON DELETE RESTRICT,
            actor_user_id UUID REFERENCES users(id)   ON DELETE SET NULL,
            action        VARCHAR(100) NOT NULL,
            target_type   VARCHAR(50),
            target_id     VARCHAR(100),
            meta          JSONB,
            created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )
    # Plain btree; Postgres scans it backwards for recent-first reads
    # (WHERE tenant_id=? ORDER BY created_at DESC), so no DESC needed.
    op.execute(
        "CREATE INDEX ix_audit_logs_tenant_created "
        "ON audit_logs(tenant_id, created_at);"
    )

    # ------------------------------------------------------------------ #
    # Rule Engine (global config — no tenant_id)
    # ------------------------------------------------------------------ #
    op.execute(
        """
        CREATE TABLE indicators (
            id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code         VARCHAR(50)  UNIQUE NOT NULL,
            name_kr      VARCHAR(100) NOT NULL,
            name_en      VARCHAR(100),
            is_mandatory BOOLEAN      NOT NULL,
            created_at   TIMESTAMPTZ  NOT NULL DEFAULT now()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE indicator_thresholds (
            id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            indicator_code       VARCHAR(50)  NOT NULL REFERENCES indicators(code),
            certification_status VARCHAR(20)  NOT NULL,
            school_type          VARCHAR(20)  NOT NULL,
            region               VARCHAR(20),
            applicant_type       VARCHAR(20),
            min_students         INT,
            max_students         INT,
            judge_type           VARCHAR(10)  NOT NULL,
            comparator           VARCHAR(5)   NOT NULL,
            threshold_value      DECIMAL(6,2) NOT NULL,
            required_grade       VARCHAR(20),
            effective_year       INT          NOT NULL,
            note                 TEXT,
            created_at           TIMESTAMPTZ  NOT NULL DEFAULT now(),
            CONSTRAINT ck_thr_cert_status
                CHECK (certification_status IN ('CERTIFIED','NOT_CERTIFIED')),
            CONSTRAINT ck_thr_school_type
                CHECK (school_type IN ('4YEAR','COLLEGE','GRAD_SCHOOL')),
            CONSTRAINT ck_thr_region
                CHECK (region IS NULL OR region IN ('METRO','NON_METRO')),
            CONSTRAINT ck_thr_applicant_type
                CHECK (applicant_type IS NULL OR applicant_type IN ('NEW','ENROLLED')),
            CONSTRAINT ck_thr_judge_type
                CHECK (judge_type IN ('COUNT','RATIO')),
            CONSTRAINT ck_thr_comparator
                CHECK (comparator IN ('LT','LTE','GT','GTE')),
            CONSTRAINT uq_indicator_thresholds UNIQUE NULLS NOT DISTINCT
                (indicator_code, certification_status, school_type,
                 region, applicant_type, min_students, effective_year)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE risk_status_rules (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            indicator_code  VARCHAR(50)  NOT NULL REFERENCES indicators(code),
            status_code     VARCHAR(30)  NOT NULL,
            comparator      VARCHAR(5)   NOT NULL,
            threshold_value DECIMAL(6,2) NOT NULL,
            school_type     VARCHAR(20),
            min_students    INT,
            max_students    INT,
            effective_year  INT          NOT NULL,
            created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
            CONSTRAINT ck_rsr_status
                CHECK (status_code IN
                    ('NORMAL','CERTIFICATION_RISK','INVESTIGATION_RISK')),
            CONSTRAINT ck_rsr_comparator
                CHECK (comparator IN ('LT','LTE','GT','GTE')),
            CONSTRAINT ck_rsr_school_type
                CHECK (school_type IS NULL OR
                       school_type IN ('4YEAR','COLLEGE','GRAD_SCHOOL'))
        );
        """
    )

    op.execute(
        """
        CREATE TABLE indicator_results (
            id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id        UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            indicator_code   VARCHAR(50) NOT NULL REFERENCES indicators(code),
            eval_year        INT NOT NULL,
            applicant_type   VARCHAR(20),
            numerator        DECIMAL(10,2),
            denominator      DECIMAL(10,2),
            calculated_value DECIMAL(6,2),
            passed           BOOLEAN,
            risk_status      VARCHAR(30),
            threshold_id     UUID REFERENCES indicator_thresholds(id),
            calculated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_res_applicant_type
                CHECK (applicant_type IS NULL OR
                       applicant_type IN ('NEW','ENROLLED')),
            CONSTRAINT ck_res_risk_status
                CHECK (risk_status IS NULL OR risk_status IN
                    ('NORMAL','CERTIFICATION_RISK','INVESTIGATION_RISK')),
            CONSTRAINT uq_indicator_results UNIQUE NULLS NOT DISTINCT
                (tenant_id, indicator_code, eval_year, applicant_type)
        );
        """
    )
    op.execute(
        "CREATE INDEX ix_indicator_results_tenant_year "
        "ON indicator_results(tenant_id, eval_year);"
    )


def downgrade() -> None:
    # Reverse dependency order.
    op.execute("DROP TABLE IF EXISTS indicator_results;")
    op.execute("DROP TABLE IF EXISTS risk_status_rules;")
    op.execute("DROP TABLE IF EXISTS indicator_thresholds;")
    op.execute("DROP TABLE IF EXISTS indicators;")
    op.execute("DROP TABLE IF EXISTS audit_logs;")
    op.execute("DROP TABLE IF EXISTS users;")
    op.execute("DROP TABLE IF EXISTS tenants;")
