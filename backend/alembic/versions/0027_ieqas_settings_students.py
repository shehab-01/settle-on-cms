"""IEQAS v2.3: 대학 기준 설정 (WO-01) and student fields (WO-02).

Additive: existing columns stay so the current screens keep working until the
v2.3 code replaces them (docs/ieqas-decisions.md #44).

  tenants:
    + track (new | monitoring | survey), backfilled from certification_status
      (CERTIFIED -> monitoring, NOT_CERTIFIED -> survey)
    + sido (시·도; 수도권 is decided by rule REGION_CAPITAL; NULL -> legacy region)
    + integrated_with_college, course_type
    + tuition_basis_option, law_basis_option, law_exclude_leavers, new_teps_basis
    + enrolled_foreign_count (불법체류 모수, backfilled from enrollment_count),
      total_foreign_count (중도탈락 구간, 공시 4-바-2 총계 A),
      new_foreign_override_degree / _grad, illegal_stay_count_official
    + video30_rule_exists, video30_rule_text, is_demo
  students:
    degree_program  + ASSOCIATE (전문학사), INTEGRATED (석박사통합),
                      PRO_TECH_MASTER (전문기술석사)
    academic_status + WITHDRAWN (자퇴), COMPLETED (수료)
    + course_type, admission_kind, entry_track, admission_term, admission_date,
      status_changed_on, english_country, field_group

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-21
"""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- tenants ------------------------------------------------------------
    op.execute("ALTER TABLE tenants ADD COLUMN track VARCHAR(20);")
    op.execute(
        "UPDATE tenants SET track = CASE certification_status "
        "WHEN 'NOT_CERTIFIED' THEN 'survey' ELSE 'monitoring' END;"
    )
    op.execute("ALTER TABLE tenants ALTER COLUMN track SET DEFAULT 'monitoring';")
    op.execute("ALTER TABLE tenants ALTER COLUMN track SET NOT NULL;")
    op.execute(
        "ALTER TABLE tenants ADD CONSTRAINT ck_tenants_track "
        "CHECK (track IN ('new','monitoring','survey'));"
    )
    op.execute(
        """
        ALTER TABLE tenants
            ADD COLUMN sido VARCHAR(20),
            ADD COLUMN integrated_with_college BOOLEAN NOT NULL DEFAULT false,
            ADD COLUMN course_type VARCHAR(20) NOT NULL DEFAULT 'degree',
            ADD COLUMN tuition_basis_option VARCHAR(10) NOT NULL DEFAULT 'option1',
            ADD COLUMN law_basis_option VARCHAR(10) NOT NULL DEFAULT 'option1',
            ADD COLUMN law_exclude_leavers BOOLEAN NOT NULL DEFAULT false,
            ADD COLUMN new_teps_basis VARCHAR(10) NOT NULL DEFAULT 'form_326',
            ADD COLUMN enrolled_foreign_count INTEGER,
            ADD COLUMN total_foreign_count INTEGER,
            ADD COLUMN new_foreign_override_degree INTEGER,
            ADD COLUMN new_foreign_override_grad INTEGER,
            ADD COLUMN illegal_stay_count_official INTEGER,
            ADD COLUMN video30_rule_exists BOOLEAN,
            ADD COLUMN video30_rule_text TEXT,
            ADD COLUMN is_demo BOOLEAN NOT NULL DEFAULT false;
        """
    )
    op.execute("UPDATE tenants SET enrolled_foreign_count = enrollment_count;")
    op.execute(
        "ALTER TABLE tenants ADD CONSTRAINT ck_tenants_tuition_basis "
        "CHECK (tuition_basis_option IN ('option1','option2'));"
    )
    op.execute(
        "ALTER TABLE tenants ADD CONSTRAINT ck_tenants_law_basis "
        "CHECK (law_basis_option IN ('option1','option2'));"
    )
    op.execute(
        "ALTER TABLE tenants ADD CONSTRAINT ck_tenants_new_teps "
        "CHECK (new_teps_basis IN ('form_326','table_202'));"
    )
    op.execute(
        "ALTER TABLE tenants ADD CONSTRAINT ck_tenants_ieqas_counts_nonneg CHECK ("
        "enrolled_foreign_count >= 0 AND total_foreign_count >= 0 "
        "AND new_foreign_override_degree >= 0 AND new_foreign_override_grad >= 0 "
        "AND illegal_stay_count_official >= 0);"
    )

    # --- students -----------------------------------------------------------
    op.execute("ALTER TABLE students DROP CONSTRAINT ck_students_degree;")
    op.execute(
        "ALTER TABLE students ADD CONSTRAINT ck_students_degree CHECK ("
        "degree_program IS NULL OR degree_program IN "
        "('UNDERGRAD','ASSOCIATE','MASTERS','DOCTORAL','INTEGRATED','PRO_TECH_MASTER'));"
    )
    op.execute("ALTER TABLE students DROP CONSTRAINT ck_students_status;")
    op.execute(
        "ALTER TABLE students ADD CONSTRAINT ck_students_status CHECK ("
        "academic_status IN "
        "('ENROLLED','LEAVE','WITHDRAWN','EXPELLED','GRADUATED','COMPLETED'));"
    )
    op.execute(
        """
        ALTER TABLE students
            ADD COLUMN course_type VARCHAR(20) NOT NULL DEFAULT 'degree',
            ADD COLUMN admission_kind VARCHAR(20),
            ADD COLUMN entry_track VARCHAR(20),
            ADD COLUMN admission_term VARCHAR(6),
            ADD COLUMN admission_date DATE,
            ADD COLUMN status_changed_on DATE,
            ADD COLUMN english_country BOOLEAN NOT NULL DEFAULT false,
            ADD COLUMN field_group VARCHAR(120);
        """
    )
    op.execute(
        "ALTER TABLE students ADD CONSTRAINT ck_students_admission_kind CHECK ("
        "admission_kind IS NULL OR admission_kind IN ('FRESHMAN','TRANSFER','READMISSION'));"
    )
    op.execute(
        "ALTER TABLE students ADD CONSTRAINT ck_students_entry_track CHECK ("
        "entry_track IS NULL OR entry_track IN ('KO_GENERAL','KO_ARTS','ENGLISH'));"
    )
    op.execute(
        "ALTER TABLE students ADD CONSTRAINT ck_students_admission_term CHECK ("
        "admission_term IS NULL OR admission_term ~ '^[0-9]{4}-[12]$');"
    )


def downgrade() -> None:
    # --- students -----------------------------------------------------------
    for name in ("admission_term", "entry_track", "admission_kind"):
        op.execute(f"ALTER TABLE students DROP CONSTRAINT IF EXISTS ck_students_{name};")
    op.execute(
        """
        ALTER TABLE students
            DROP COLUMN IF EXISTS field_group,
            DROP COLUMN IF EXISTS english_country,
            DROP COLUMN IF EXISTS status_changed_on,
            DROP COLUMN IF EXISTS admission_date,
            DROP COLUMN IF EXISTS admission_term,
            DROP COLUMN IF EXISTS entry_track,
            DROP COLUMN IF EXISTS admission_kind,
            DROP COLUMN IF EXISTS course_type;
        """
    )
    op.execute("ALTER TABLE students DROP CONSTRAINT IF EXISTS ck_students_status;")
    op.execute("UPDATE students SET academic_status = 'EXPELLED' WHERE academic_status = 'WITHDRAWN';")
    op.execute("UPDATE students SET academic_status = 'GRADUATED' WHERE academic_status = 'COMPLETED';")
    op.execute(
        "ALTER TABLE students ADD CONSTRAINT ck_students_status CHECK ("
        "academic_status IN ('ENROLLED','LEAVE','GRADUATED','EXPELLED'));"
    )
    op.execute("ALTER TABLE students DROP CONSTRAINT IF EXISTS ck_students_degree;")
    op.execute("UPDATE students SET degree_program = 'UNDERGRAD' WHERE degree_program = 'ASSOCIATE';")
    op.execute("UPDATE students SET degree_program = 'DOCTORAL' WHERE degree_program = 'INTEGRATED';")
    op.execute("UPDATE students SET degree_program = 'MASTERS' WHERE degree_program = 'PRO_TECH_MASTER';")
    op.execute(
        "ALTER TABLE students ADD CONSTRAINT ck_students_degree CHECK ("
        "degree_program IS NULL OR degree_program IN ('UNDERGRAD','MASTERS','DOCTORAL'));"
    )

    # --- tenants ------------------------------------------------------------
    for name in ("ieqas_counts_nonneg", "new_teps", "law_basis", "tuition_basis", "track"):
        op.execute(f"ALTER TABLE tenants DROP CONSTRAINT IF EXISTS ck_tenants_{name};")
    op.execute(
        """
        ALTER TABLE tenants
            DROP COLUMN IF EXISTS is_demo,
            DROP COLUMN IF EXISTS video30_rule_text,
            DROP COLUMN IF EXISTS video30_rule_exists,
            DROP COLUMN IF EXISTS illegal_stay_count_official,
            DROP COLUMN IF EXISTS new_foreign_override_grad,
            DROP COLUMN IF EXISTS new_foreign_override_degree,
            DROP COLUMN IF EXISTS total_foreign_count,
            DROP COLUMN IF EXISTS enrolled_foreign_count,
            DROP COLUMN IF EXISTS new_teps_basis,
            DROP COLUMN IF EXISTS law_exclude_leavers,
            DROP COLUMN IF EXISTS law_basis_option,
            DROP COLUMN IF EXISTS tuition_basis_option,
            DROP COLUMN IF EXISTS course_type,
            DROP COLUMN IF EXISTS integrated_with_college,
            DROP COLUMN IF EXISTS sido,
            DROP COLUMN IF EXISTS track;
        """
    )
