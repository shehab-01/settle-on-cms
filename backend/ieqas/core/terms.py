"""Academic term helpers (calendar facts, not thresholds)."""

import calendar
import re
from datetime import date

_TERM = re.compile(r"^\s*(\d{4})\s*[-./]?\s*([12])\s*$")
_TERM_KO = re.compile(r"(\d{4})\s*년도?\s*([12])\s*학기")


def normalize_term(text: str | None) -> str | None:
    """'2025-2', '2025.2', '20252', '2025년도 2학기' → '2025-2'."""
    if text is None:
        return None
    text = str(text).strip()
    if not text:
        return None
    m = _TERM.match(text) or _TERM_KO.search(text)
    return f"{m.group(1)}-{m.group(2)}" if m else None


def term_label(term: str) -> str:
    """'2025-2' → '2025년도 2학기' (the form's dropdown text)."""
    year, half = term.split("-")
    return f"{year}년도 {half}학기"


def term_start(term: str | None) -> date | None:
    """Nominal first day of a term: 1학기 = March 1, 2학기 = September 1."""
    if not term:
        return None
    year, half = term.split("-")
    return date(int(year), 3 if half == "1" else 9, 1)


def term_end(term: str | None) -> date | None:
    """Nominal last day of a term: 1학기 = August 31, 2학기 = the last day of February of the next year."""
    if not term:
        return None
    year, half = (int(p) for p in term.split("-"))
    if half == 1:
        return date(year, 8, 31)
    return date(year + 1, 2, calendar.monthrange(year + 1, 2)[1])


def term_of(day: date | None) -> str | None:
    """The term a day falls in: March–August = 1학기, September–February = 2학기 (of the earlier year)."""
    if day is None:
        return None
    if 3 <= day.month <= 8:
        return f"{day.year}-1"
    return f"{day.year if day.month >= 9 else day.year - 1}-2"


def months_before(day: date, months: int) -> date:
    """The same day ``months`` calendar months earlier (clamped to the month's last day)."""
    index = day.year * 12 + day.month - 1 - months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))
