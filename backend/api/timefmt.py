"""Times shown on screen are Korean time (WO-U3).

The database keeps exact moments (timestamptz, UTC); only the text the screens show is converted. Korea has no
daylight saving time, so a fixed +09:00 offset is exact and needs no time zone database in the image.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9), "KST")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def kst_text(value: datetime | None, empty: str = "-") -> str:
    """'YYYY.MM.DD HH:MM' in Korean time. A naive value is read as UTC (how the old code stored times)."""
    if value is None:
        return empty
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(KST).strftime("%Y.%m.%d %H:%M")
