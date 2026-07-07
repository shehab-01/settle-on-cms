"""Risk scoring configuration — DB-driven (per CEO doc: risk classification levels
must be managed as database-driven config).

kind='SIGNAL': `code` is a risk signal, `value` its point weight.
kind='LEVEL':  `code` is a tone cutoff (HIGH/MID), `value` the minimum score.

Global (not tenant-scoped), like indicator_thresholds.
"""

import uuid

from sqlalchemy import Integer, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from database import Base
from models.mixins import TimestampMixin


class RiskRule(Base, TimestampMixin):
    __tablename__ = "risk_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    kind: Mapped[str] = mapped_column(String(10), nullable=False)   # SIGNAL | LEVEL
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    value: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_year: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(String(200))

    __table_args__ = (
        UniqueConstraint("kind", "code", "effective_year", name="uq_risk_rules"),
    )
