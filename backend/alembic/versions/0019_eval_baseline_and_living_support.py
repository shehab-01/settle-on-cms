"""tenants: new_student_count + eval_year baselines; tuition: living_support.

- tenants.new_student_count — 신입 유학생 수 (직전년도 2학기 + 평가연도 1학기 신·편입).
  The LANGUAGE(NEW) denominator per the 편람 산식. Nullable: when unset the
  calc falls back to the uploaded NEW-row count (the official 서식 requires the
  sheet to list every new student, so a complete sheet's row count IS the 분모).
- tenants.eval_year — the active 평가연도. Nullable: falls back to the app
  default (api/config.DEFAULT_EVAL_YEAR).
- tuition_records.living_support — 실질적 생활비 지원 금액 (기숙사비 대납 등).
  Per 편람, this portion of 장학금 is NOT a scholarship and must not be
  subtracted from the net-tuition numerator.
- ck_thr_applicant_type widened to allow 'RELAXED' — the 중도탈락 통과 시
  불법체류율 완화 기준 rows (편람 p.18) live in indicator_thresholds under
  applicant_type='RELAXED'.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenants",
        sa.Column("new_student_count", sa.Integer(), nullable=True),
    )
    op.add_column(
        "tenants",
        sa.Column("eval_year", sa.Integer(), nullable=True),
    )
    op.create_check_constraint(
        "ck_tenants_new_student_nonneg", "tenants", "new_student_count >= 0"
    )
    op.add_column(
        "tuition_records",
        sa.Column(
            "living_support",
            sa.Numeric(12, 2),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.drop_constraint("ck_thr_applicant_type", "indicator_thresholds", type_="check")
    op.create_check_constraint(
        "ck_thr_applicant_type",
        "indicator_thresholds",
        "applicant_type IS NULL OR applicant_type IN ('NEW','ENROLLED','RELAXED')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_thr_applicant_type", "indicator_thresholds", type_="check")
    op.create_check_constraint(
        "ck_thr_applicant_type",
        "indicator_thresholds",
        "applicant_type IS NULL OR applicant_type IN ('NEW','ENROLLED')",
    )
    op.drop_column("tuition_records", "living_support")
    op.drop_constraint("ck_tenants_new_student_nonneg", "tenants", type_="check")
    op.drop_column("tenants", "eval_year")
    op.drop_column("tenants", "new_student_count")
