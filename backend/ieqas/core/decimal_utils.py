"""Exact arithmetic for indicator values.

Rules (decision 3):
- money is summed in won (integers) and each total is truncated to 천원 before any ratio;
- ratios are computed in ``Decimal`` at high precision and rounded once, half-up, to 2 places,
  matching the 01 reports ("소수점 셋째자리에서 반올림") and Excel's ROUND;
- Python's ``round()`` and floats are never used.

Why 50 digits is enough: a ratio of integers p/q that is not exactly a tie (x.xx5) is at least
1/(2000·q) away from one. With q far below 10^20 that gap exceeds the 10^-48 error of a 50-digit
division, so the half-up decision is always the exact one. Exact ties are terminating decimals and
are represented exactly.
"""

from decimal import ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_UP, Decimal, localcontext

PRECISION = 50


def to_decimal(value: int | str | Decimal) -> Decimal:
    if isinstance(value, bool):
        raise TypeError("bool is not a number here")
    if isinstance(value, float):
        raise TypeError("floats are not allowed in indicator arithmetic; pass int, str or Decimal")
    if isinstance(value, Decimal):
        return value
    return Decimal(value)


def round_half_up(value: Decimal, places: int = 2) -> Decimal:
    """Round half away from zero (Excel ROUND / Decimal ROUND_HALF_UP)."""
    quantum = Decimal(1).scaleb(-places)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        return value.quantize(quantum, rounding=ROUND_HALF_UP)


def won_to_thousand(won: int | Decimal) -> int:
    """Truncate a won total to 천원 ("원단위 실제 액수 끝 세자리 절사")."""
    with localcontext() as ctx:
        ctx.prec = PRECISION
        return int((to_decimal(won) / 1000).to_integral_value(rounding=ROUND_DOWN))


def floor_int(value: Decimal) -> int:
    with localcontext() as ctx:
        ctx.prec = PRECISION
        return int(value.to_integral_value(rounding=ROUND_FLOOR))


def percent(numerator: int | Decimal, denominator: int | Decimal, places: int = 2) -> Decimal | None:
    """``ROUND(numerator/denominator*100, places)``; ``None`` when the denominator is zero (#DIV/0!)."""
    n, d = to_decimal(numerator), to_decimal(denominator)
    if d == 0:
        return None
    with localcontext() as ctx:
        ctx.prec = PRECISION
        return round_half_up(n / d * 100, places)


def format_decimal(value: Decimal | None) -> str | None:
    """Plain string without exponent or trailing zeros beyond the value (e.g. 6.5, 80, 3.5)."""
    if value is None:
        return None
    text = format(value.normalize(), "f")
    return text
