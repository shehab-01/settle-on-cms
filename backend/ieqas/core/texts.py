"""Wording helpers for messages (display only, no thresholds)."""

SHOWN = 10  # names quoted in one message


def quoted(names) -> str:
    """'a, b, c', and after ten of them '… 외 5명'."""
    names = sorted(names)
    more = f" 외 {len(names) - SHOWN}명" if len(names) > SHOWN else ""
    return f"{', '.join(names[:SHOWN])}{more}"
