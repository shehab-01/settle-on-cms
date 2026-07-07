"""upload_mapping_profiles — saved column mappings for non-standard Excel.

Universities submit files whose column layout may differ from the official
templates. The mapping UI lets staff map file columns to template fields once;
the mapping is stored here keyed by (tenant, template, header fingerprint) and
auto-applied on the next upload with the same header shape.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "upload_mapping_profiles",
        sa.Column(
            "id", UUID(as_uuid=True), primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "tenant_id", UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("template_code", sa.String(40), nullable=False),
        sa.Column("header_fingerprint", sa.String(64), nullable=False),
        sa.Column("mapping", JSONB, nullable=False),
        sa.Column("name", sa.String(100), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            server_default=sa.text("now()"), nullable=False,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True),
            server_default=sa.text("now()"), nullable=False,
        ),
        sa.UniqueConstraint(
            "tenant_id", "template_code", "header_fingerprint",
            name="uq_upload_mapping_profile",
        ),
    )
    op.create_index(
        "ix_upload_mapping_tenant", "upload_mapping_profiles", ["tenant_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_upload_mapping_tenant", table_name="upload_mapping_profiles")
    op.drop_table("upload_mapping_profiles")
