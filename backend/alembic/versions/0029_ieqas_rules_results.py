"""IEQAS v2.3: track-keyed Rule Engine (WO-03), verdicts (WO-11) and 소명 전/후 results.

  + rule_configs     thresholds keyed by (indicator, track, school_type, course_type,
                     year) + variant / param / tier; tenant_id NULL = national default,
                     a tenant row overrides it. Values use the IEQAS core's vocabulary
                     (school_type univ4 | college | grad_univ, '*' = all). Seeded from
                     backend/ieqas/rules/seed by seeds/rule_configs.py.
  + verdict_results  one track verdict per school and evaluation year
  indicator_results  + stage (before | after; NULL = a single yearly value, i.e. imported
                     history and rows written before v2.3), track, course_type, status,
                     judgment, threshold_text, detail; numerator / denominator widened to
                     NUMERIC(18,2), calculated_value to NUMERIC(9,2); uq_indicator_results
                     now includes stage (same name, so existing upserts keep working)
  indicators         + VIDEO30 (단순동영상 30% 규정, 실태조사 핵심3); the five existing
                     codes are inserted too when missing, so results always have a parent

indicator_thresholds stays until the old recalc is retired (decisions #44, #48).

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-21
"""

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE rule_configs (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   UUID REFERENCES tenants(id) ON DELETE CASCADE,
            rule_key    VARCHAR(160) NOT NULL,
            indicator   VARCHAR(40) NOT NULL,
            track       VARCHAR(20) NOT NULL,
            school_type VARCHAR(20) NOT NULL,
            course_type VARCHAR(20) NOT NULL,
            year        INTEGER NOT NULL,
            variant     VARCHAR(40) NOT NULL DEFAULT '',
            param       VARCHAR(40) NOT NULL DEFAULT '',
            tier        INTEGER,
            lower_bound NUMERIC(14,4),
            upper_bound NUMERIC(14,4),
            comparator  VARCHAR(4),
            value       NUMERIC(14,4),
            value_text  TEXT,
            unit        VARCHAR(10),
            outcome     VARCHAR(10),
            valid_from  DATE,
            valid_to    DATE,
            mapping_key VARCHAR(160),
            source      TEXT,
            status      VARCHAR(80) NOT NULL DEFAULT '확정',
            note        TEXT,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_rule_configs_key UNIQUE NULLS NOT DISTINCT
                (tenant_id, indicator, track, school_type, course_type, year, variant, param, tier),
            CONSTRAINT ck_rule_configs_track
                CHECK (track IN ('new','monitoring','survey','*')),
            CONSTRAINT ck_rule_configs_school_type
                CHECK (school_type IN ('univ4','college','grad_univ','*')),
            CONSTRAINT ck_rule_configs_comparator
                CHECK (comparator IS NULL OR comparator IN ('gte','gt','lte','lt','eq')),
            CONSTRAINT ck_rule_configs_outcome
                CHECK (outcome IS NULL OR outcome IN ('pass','poor'))
        );
        """
    )
    op.execute("CREATE INDEX ix_rule_configs_lookup ON rule_configs (course_type, year, indicator);")

    op.execute(
        """
        CREATE TABLE verdict_results (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            course_type VARCHAR(20) NOT NULL DEFAULT 'degree',
            eval_year   INTEGER NOT NULL,
            track       VARCHAR(20) NOT NULL,
            verdict     VARCHAR(40) NOT NULL,
            detail      JSONB NOT NULL DEFAULT '{}'::jsonb,
            computed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_verdict_result UNIQUE (tenant_id, course_type, eval_year),
            CONSTRAINT ck_verdict_track CHECK (track IN ('new','monitoring','survey'))
        );
        """
    )

    op.execute(
        """
        ALTER TABLE indicator_results
            ADD COLUMN stage VARCHAR(10),
            ADD COLUMN track VARCHAR(20),
            ADD COLUMN course_type VARCHAR(20) NOT NULL DEFAULT 'degree',
            ADD COLUMN status VARCHAR(20),
            ADD COLUMN judgment VARCHAR(20),
            ADD COLUMN threshold_text VARCHAR(200),
            ADD COLUMN detail JSONB,
            ALTER COLUMN numerator TYPE NUMERIC(18,2),
            ALTER COLUMN denominator TYPE NUMERIC(18,2),
            ALTER COLUMN calculated_value TYPE NUMERIC(9,2),
            ADD CONSTRAINT ck_indicator_results_stage
                CHECK (stage IS NULL OR stage IN ('before','after')),
            ADD CONSTRAINT ck_indicator_results_status
                CHECK (status IS NULL OR status IN ('ok','not_computable','excluded','missing_input')),
            ADD CONSTRAINT ck_indicator_results_judgment
                CHECK (judgment IS NULL OR judgment IN ('met','not_met','poor','not_poor'));
        """
    )
    op.execute("ALTER TABLE indicator_results DROP CONSTRAINT uq_indicator_results;")
    op.execute(
        "ALTER TABLE indicator_results ADD CONSTRAINT uq_indicator_results UNIQUE NULLS NOT DISTINCT "
        "(tenant_id, indicator_code, eval_year, applicant_type, stage);"
    )

    op.execute(
        """
        INSERT INTO indicators (code, name_kr, name_en, is_mandatory) VALUES
            ('ILLEGAL_STAY',   '불법체류율',          'Illegal Overstay Rate',           true),
            ('DROPOUT_RATE',   '중도탈락률',          'Dropout Rate',                    false),
            ('TUITION_BURDEN', '등록금부담률',        'Tuition Burden Ratio',            false),
            ('KOREAN_LAW_EDU', '한국법령이수율',      'Korean Law Education Completion', false),
            ('LANGUAGE',       '공인언어능력',        'Certified Language Proficiency',  false),
            ('VIDEO30',        '단순동영상 30% 규정', 'Video Lecture 30% Rule',          false)
        ON CONFLICT (code) DO NOTHING;
        """
    )


def downgrade() -> None:
    # Engine rows (stage before/after) have no place in the old shape.
    op.execute("DELETE FROM indicator_results WHERE stage IS NOT NULL OR indicator_code = 'VIDEO30';")
    op.execute("DELETE FROM indicators WHERE code = 'VIDEO30';")
    op.execute("ALTER TABLE indicator_results DROP CONSTRAINT IF EXISTS uq_indicator_results;")
    op.execute(
        "ALTER TABLE indicator_results ADD CONSTRAINT uq_indicator_results UNIQUE NULLS NOT DISTINCT "
        "(tenant_id, indicator_code, eval_year, applicant_type);"
    )
    for name in ("judgment", "status", "stage"):
        op.execute(f"ALTER TABLE indicator_results DROP CONSTRAINT IF EXISTS ck_indicator_results_{name};")
    op.execute(
        """
        ALTER TABLE indicator_results
            ALTER COLUMN calculated_value TYPE NUMERIC(6,2),
            ALTER COLUMN denominator TYPE NUMERIC(10,2),
            ALTER COLUMN numerator TYPE NUMERIC(10,2),
            DROP COLUMN IF EXISTS detail,
            DROP COLUMN IF EXISTS threshold_text,
            DROP COLUMN IF EXISTS judgment,
            DROP COLUMN IF EXISTS status,
            DROP COLUMN IF EXISTS course_type,
            DROP COLUMN IF EXISTS track,
            DROP COLUMN IF EXISTS stage;
        """
    )
    op.execute("DROP TABLE IF EXISTS verdict_results;")
    op.execute("DROP TABLE IF EXISTS rule_configs;")
