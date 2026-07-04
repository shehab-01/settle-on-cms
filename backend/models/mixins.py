"""Shared timestamp mixins for ORM models.

The declarative Base is defined in `database.py` (do not create a second one).
These mixins are combined with that Base in the model modules.

- CreatedAtMixin  -> created_at only  (append-only / config rows)
- TimestampMixin  -> created_at + updated_at (mutable rows)
"""

from datetime import datetime, timezone

from sqlalchemy import DateTime, text
from sqlalchemy.orm import Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
        nullable=False,
    )


class TimestampMixin(CreatedAtMixin):
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
        onupdate=_utcnow,
        nullable=False,
    )
