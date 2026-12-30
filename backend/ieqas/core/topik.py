"""The 급 written in a TOPIK cell. Points are never guessed into a 급: "TOPIK 185" has none, "2급(145점)" is 2."""

import re

_LEVEL = re.compile(r"(?<![\d.~-])(\d+)\s*등?급")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
TOP = 6


def topik_grade(text: str | None) -> int | None:
    """The one 급 (1~6) the text names, or its only number when that can be a 급 ("4", "TOPIK 4"); None when it is
    missing, out of range, or not clear ("TOPIK 185", "3급 4급")."""
    s = str(text or "")
    levels = {int(n) for n in _LEVEL.findall(s)}
    if not levels:
        numbers = _NUMBER.findall(s)
        if len(numbers) != 1 or float(numbers[0]) % 1 or re.search(r"\d\s*점", s):
            return None
        levels = {int(float(numbers[0]))}
    level = levels.pop()
    return level if not levels and 1 <= level <= TOP else None
