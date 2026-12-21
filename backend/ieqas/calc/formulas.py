"""The 2026 02-workbook formulas and their exact implementations.

Each ``*_EXCEL`` string is the formula in the official template, with the input cells as placeholders. Tests
fill the placeholders from ``form_cell_map`` and compare with the formula in each template, so a template change
fails loudly. The functions compute the same thing exactly (see ``ieqas.core.decimal_utils``).
"""

from collections.abc import Sequence
from decimal import Decimal, localcontext

from ieqas.core.decimal_utils import PRECISION, percent, round_half_up, to_decimal

TUITION_EXCEL = "=ROUND((({c}-{d})/{b})/(({f}-{g})/{e})*100,2)"
LAW_RATE_EXCEL = "=ROUND({sum}/{enrolled}*100,2)"
LAW_SUM_EXCEL = "=SUM({first}:{last})"
LANG_NEW_BEFORE_EXCEL = "=ROUND(({n1}+{n2}+{n3}+{n4})/({d1}+{d2})*100,2)"
LANG_ENR_BEFORE_EXCEL = "=ROUND(({n1}+{n2}+{n3}+{n4}+{n5}+{n6})/({d1}+{d2})*100,2)"
LANG_AFTER_EXCEL = "=ROUND(({n1}+{n2}+{n3}+{n4}+{n5}+{n6}+{n7}+{n8})/({d1}+{d2})*100,2)"
CHECK_EXCEL = "={auto}={review}"


def tuition_ratio(b: int, c: int, d: int, e: int, f: int, g: int) -> Decimal | None:
    """등록금 부담률 = ROUND(((②-③)/①)/((⑤-⑥)/④)*100, 2) on 천원 values; None where Excel shows #DIV/0!."""
    B, C, D, E, F, G = (to_decimal(v) for v in (b, c, d, e, f, g))
    if B == 0 or E == 0 or F - G == 0:
        return None
    with localcontext() as ctx:
        ctx.prec = PRECISION
        return round_half_up(((C - D) / B) / ((F - G) / E) * 100)


def law_rate(enrolled: int, participants: int) -> Decimal | None:
    """이수율 = ROUND(②/①*100, 2)."""
    return percent(participants, enrolled)


def lang_ratio(numerators: Sequence[int], denominators: Sequence[int]) -> Decimal | None:
    """언어능력 = ROUND(sum(numerators)/sum(denominators)*100, 2)."""
    return percent(sum(numerators), sum(denominators))


def dropout_rate(dropped: int, enrolled: int) -> Decimal | None:
    """중도탈락률 = (①/②)*100. The C-1 cell is typed by the school (no formula); 01 reports: round at 3rd decimal."""
    return percent(dropped, enrolled)
