"""Fill and read cells of the official 02 workbooks."""

from __future__ import annotations

import warnings
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl

Cells = dict[tuple[str, str], Any]  # (sheet name, cell) -> value


def _quiet_load(path: Path, **kwargs):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # data-validation / conditional-format extensions
        return openpyxl.load_workbook(path, **kwargs)


def fill(template: Path, out: Path, values: Cells) -> Path:
    """Copy the template with the given input cells set; formulas are kept for recalculation."""
    wb = _quiet_load(template)
    for (sheet, cell), value in values.items():
        wb[sheet][cell] = int(value) if isinstance(value, Decimal) and value == value.to_integral() else value
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


def read_formulas(path: Path, cells: list[tuple[str, str]]) -> dict[tuple[str, str], Any]:
    wb = _quiet_load(path)
    return {(s, c): wb[s][c].value for s, c in cells}


def read_values(path: Path, cells: list[tuple[str, str]]) -> dict[tuple[str, str], Any]:
    """Cached (calculated) values, as LibreOffice or Excel saved them."""
    wb = _quiet_load(path, data_only=True)
    return {(s, c): wb[s][c].value for s, c in cells}


def as_decimal(value: Any) -> Decimal | None:
    """Excel numbers come back as floats; repr gives the shortest decimal that round-trips (84.67, not 84.6699…)."""
    if value is None or isinstance(value, str):
        return None
    if isinstance(value, bool):
        raise TypeError("boolean cell")
    return Decimal(repr(value)) if isinstance(value, float) else Decimal(value)
