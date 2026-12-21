"""IEQAS v2.3: form data the calculation core reads (WO-04..WO-09).

Additive (docs/ieqas-decisions.md #44, #47). Existing form tables gain the v2.3
columns; the unique keys that still say "one row per student" (tuition per
semester, law attendance per program) change together with the uploads that
write them, so today's screens keep working.

  tuition_records            form (6): + row_no, billed_amount (고지액, 원), paid_date,
                             payment_method, refunded_or_leave, scholarship_type,
                             scholarship_paid_date, note, is_claim; tuition_paid nullable
                             (scholarship = 장학금액)
  law_education_sessions     form (9): + name (프로그램명), minutes
                             (session_no = 프로그램ID, topic = 주요내용)
  law_education_completions  form (7): + row_no, recognition_type, is_claim, note
  attendance_records         form (4): + row_no, gpa, gpa_letter
  illegal_stay_confirmations form (5): + row_no, staff
  new: language_scores (form 2, several tests per student; replaces topik_scores),
       exemption_records (소명), claim_evidence_files (소명 증빙),
       domestic_tuition_inputs (form 10), dept_field_maps (학과 → 계열),
       disclosure_values / disclosure_imports (공시, form 11), school_name_maps

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-21
"""

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

TEST_FAMILIES = (
    "'TOPIK','TOEFL_PBT','TOEFL_CBT','TOEFL_IBT','IELTS','CEFR','TEPS','NEW_TEPS',"
    "'KIIP','SEJONG','NONE'"
)


def upgrade() -> None:
    # --- existing form tables: v2.3 columns --------------------------------
    op.execute(
        """
        ALTER TABLE tuition_records
            ADD COLUMN row_no INTEGER,
            ADD COLUMN billed_amount BIGINT,
            ADD COLUMN paid_date DATE,
            ADD COLUMN payment_method VARCHAR(10),
            ADD COLUMN refunded_or_leave BOOLEAN NOT NULL DEFAULT false,
            ADD COLUMN scholarship_type VARCHAR(20),
            ADD COLUMN scholarship_paid_date DATE,
            ADD COLUMN note TEXT,
            ADD COLUMN is_claim BOOLEAN NOT NULL DEFAULT false,
            ALTER COLUMN tuition_paid DROP NOT NULL,
            ADD CONSTRAINT ck_tuition_billed_nonneg CHECK (billed_amount >= 0);
        """
    )
    op.execute(
        """
        ALTER TABLE law_education_sessions
            ADD COLUMN name VARCHAR(200),
            ADD COLUMN minutes INTEGER,
            ADD CONSTRAINT ck_lawsession_minutes_pos CHECK (minutes > 0);
        """
    )
    op.execute(
        """
        ALTER TABLE law_education_completions
            ADD COLUMN row_no INTEGER,
            ADD COLUMN recognition_type VARCHAR(40),
            ADD COLUMN is_claim BOOLEAN NOT NULL DEFAULT false,
            ADD COLUMN note TEXT;
        """
    )
    op.execute(
        """
        ALTER TABLE attendance_records
            ADD COLUMN row_no INTEGER,
            ADD COLUMN gpa NUMERIC(4,2),
            ADD COLUMN gpa_letter VARCHAR(3);
        """
    )
    op.execute(
        """
        ALTER TABLE illegal_stay_confirmations
            ADD COLUMN row_no INTEGER,
            ADD COLUMN staff VARCHAR(100);
        """
    )

    # --- form (2) 공인언어능력: one row per test result ----------------------
    op.execute(
        f"""
        CREATE TABLE language_scores (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            course_type VARCHAR(20) NOT NULL DEFAULT 'degree',
            row_no      INTEGER,
            student_no  VARCHAR(20) NOT NULL,
            test_family VARCHAR(20) NOT NULL,
            score       NUMERIC(8,2),
            grade       VARCHAR(10),
            test_date   DATE,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_language_scores_family CHECK (test_family IN ({TEST_FAMILIES})),
            CONSTRAINT fk_language_scores_student FOREIGN KEY (tenant_id, student_no)
                REFERENCES students (tenant_id, student_no) ON DELETE CASCADE
        );
        """
    )
    op.execute(
        "CREATE INDEX ix_language_scores_tenant_student ON language_scores (tenant_id, student_no);"
    )

    # --- 소명 (WO-08) ----------------------------------------------------------
    # No FK to students: a 중도탈락 소명자 may be missing from the roster (counted with a warning).
    op.execute(
        """
        CREATE TABLE exemption_records (
            id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            course_type  VARCHAR(20) NOT NULL DEFAULT 'degree',
            indicator    VARCHAR(20) NOT NULL,
            student_no   VARCHAR(20) NOT NULL,
            code         INTEGER NOT NULL,
            other_reason TEXT,
            evidence_ref VARCHAR(300),
            status       VARCHAR(10) NOT NULL DEFAULT 'claimed',
            source       VARCHAR(10) NOT NULL DEFAULT 'upload',
            term         VARCHAR(10),
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_exemption_indicator
                CHECK (indicator IN ('lang_new','lang_enrolled','dropout')),
            CONSTRAINT ck_exemption_code_pos CHECK (code >= 1),
            CONSTRAINT ck_exemption_status CHECK (status IN ('claimed','rejected')),
            CONSTRAINT ck_exemption_source CHECK (source IN ('upload','manual'))
        );
        """
    )
    op.execute(
        "CREATE INDEX ix_exemption_tenant_indicator "
        "ON exemption_records (tenant_id, indicator, student_no);"
    )
    op.execute(
        """
        CREATE TABLE claim_evidence_files (
            id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            course_type  VARCHAR(20) NOT NULL DEFAULT 'degree',
            indicator    VARCHAR(20) NOT NULL,
            student_no   VARCHAR(20) NOT NULL,
            file_name    VARCHAR(300) NOT NULL,
            content_type VARCHAR(120) NOT NULL,
            size_bytes   INTEGER NOT NULL,
            sha256       VARCHAR(64) NOT NULL,
            content      BYTEA NOT NULL,
            uploaded_by  UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_claim_evidence_indicator
                CHECK (indicator IN ('tuition','law_edu','lang_new','lang_enrolled','dropout')),
            CONSTRAINT ck_claim_evidence_size_nonneg CHECK (size_bytes >= 0)
        );
        """
    )
    op.execute(
        "CREATE INDEX ix_claim_evidence_tenant_key "
        "ON claim_evidence_files (tenant_id, indicator, student_no);"
    )

    # --- form (10) 내국인 등록금·장학금 (WO-04) ---------------------------------
    op.execute(
        """
        CREATE TABLE domestic_tuition_inputs (
            id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id         UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            course_type       VARCHAR(20) NOT NULL DEFAULT 'degree',
            semester          VARCHAR(6) NOT NULL,
            student_count     INTEGER NOT NULL,
            tuition_total     BIGINT NOT NULL,
            scholarship_total BIGINT NOT NULL,
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_domestic_tuition_semester UNIQUE (tenant_id, course_type, semester),
            CONSTRAINT ck_domestic_tuition_nonneg CHECK (
                student_count >= 0 AND tuition_total >= 0 AND scholarship_total >= 0)
        );
        """
    )

    # --- 학과 → 계열 (WO-02) -----------------------------------------------------
    op.execute(
        """
        CREATE TABLE dept_field_maps (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            course_type VARCHAR(20) NOT NULL DEFAULT 'degree',
            department  VARCHAR(120) NOT NULL,
            field_group VARCHAR(120) NOT NULL,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_dept_field_map UNIQUE (tenant_id, course_type, department)
        );
        """
    )

    # --- 공시 (form 11, WO-07 / WO-09) ------------------------------------------
    op.execute(
        """
        CREATE TABLE disclosure_values (
            id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id              UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            course_type            VARCHAR(20) NOT NULL DEFAULT 'degree',
            indicator              VARCHAR(20) NOT NULL,
            title_year             INTEGER NOT NULL,
            base_year              INTEGER NOT NULL,
            enrolled_degree        INTEGER,
            enrolled_grad          INTEGER,
            topik_degree           INTEGER,
            topik_grad             INTEGER,
            english_track_degree   INTEGER,
            english_track_grad     INTEGER,
            english_country_degree INTEGER,
            english_country_grad   INTEGER,
            enrolled               INTEGER,
            dropped                INTEGER,
            claimed_enrolled       INTEGER,
            claimed_dropped        INTEGER,
            mismatch_reason        TEXT,
            source                 VARCHAR(10) NOT NULL DEFAULT 'manual',
            source_file            VARCHAR(300),
            created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_disclosure_value UNIQUE (tenant_id, course_type, indicator, base_year),
            CONSTRAINT ck_disclosure_indicator CHECK (indicator IN ('lang_enrolled','dropout')),
            CONSTRAINT ck_disclosure_source CHECK (source IN ('manual','import'))
        );
        """
    )
    op.execute(
        """
        CREATE TABLE disclosure_imports (
            id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            course_type  VARCHAR(20) NOT NULL DEFAULT 'degree',
            file_name    VARCHAR(300) NOT NULL,
            file_kind    VARCHAR(10) NOT NULL,
            school_level VARCHAR(12) NOT NULL,
            title_year   INTEGER NOT NULL,
            base_year    INTEGER NOT NULL,
            totals       JSONB NOT NULL DEFAULT '{}'::jsonb,
            matched_rows JSONB NOT NULL DEFAULT '[]'::jsonb,
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_disclosure_import_kind CHECK (file_kind IN ('4-1','4-2')),
            CONSTRAINT ck_disclosure_import_level
                CHECK (school_level IN ('univ','college','grad','grad_univ'))
        );
        """
    )
    op.execute(
        "CREATE INDEX ix_disclosure_imports_tenant_created "
        "ON disclosure_imports (tenant_id, created_at);"
    )
    # Global: campus-name aliases shared by every school (WO §4, 17 known mismatches).
    op.execute(
        """
        CREATE TABLE school_name_maps (
            id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            alias      VARCHAR(200) NOT NULL UNIQUE,
            canonical  VARCHAR(200) NOT NULL,
            note       TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )


def downgrade() -> None:
    for table in (
        "school_name_maps",
        "disclosure_imports",
        "disclosure_values",
        "dept_field_maps",
        "domestic_tuition_inputs",
        "claim_evidence_files",
        "exemption_records",
        "language_scores",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table};")

    op.execute(
        "ALTER TABLE illegal_stay_confirmations DROP COLUMN IF EXISTS staff, DROP COLUMN IF EXISTS row_no;"
    )
    op.execute(
        "ALTER TABLE attendance_records DROP COLUMN IF EXISTS gpa_letter, "
        "DROP COLUMN IF EXISTS gpa, DROP COLUMN IF EXISTS row_no;"
    )
    op.execute(
        "ALTER TABLE law_education_completions DROP COLUMN IF EXISTS note, "
        "DROP COLUMN IF EXISTS is_claim, DROP COLUMN IF EXISTS recognition_type, "
        "DROP COLUMN IF EXISTS row_no;"
    )
    op.execute("ALTER TABLE law_education_sessions DROP CONSTRAINT IF EXISTS ck_lawsession_minutes_pos;")
    op.execute(
        "ALTER TABLE law_education_sessions DROP COLUMN IF EXISTS minutes, DROP COLUMN IF EXISTS name;"
    )
    op.execute("ALTER TABLE tuition_records DROP CONSTRAINT IF EXISTS ck_tuition_billed_nonneg;")
    op.execute(
        "UPDATE tuition_records SET tuition_paid = COALESCE(billed_amount, 0) WHERE tuition_paid IS NULL;"
    )
    op.execute(
        """
        ALTER TABLE tuition_records
            ALTER COLUMN tuition_paid SET NOT NULL,
            DROP COLUMN IF EXISTS is_claim,
            DROP COLUMN IF EXISTS note,
            DROP COLUMN IF EXISTS scholarship_paid_date,
            DROP COLUMN IF EXISTS scholarship_type,
            DROP COLUMN IF EXISTS refunded_or_leave,
            DROP COLUMN IF EXISTS payment_method,
            DROP COLUMN IF EXISTS paid_date,
            DROP COLUMN IF EXISTS billed_amount,
            DROP COLUMN IF EXISTS row_no;
        """
    )
