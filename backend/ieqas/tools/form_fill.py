"""Put SettleOn's values into the official 02 workbook cells (form_cell_map).

Input cells get the aggregates (등록금 ①~⑥, 법령교육 ①·② per program, 언어 n1…d2, 중도탈락 values, 단순동영상 Y/N);
the 대학 검토 값 cells get SettleOn's ratio, so after recalculation each TRUE 여부 cell shows whether the template's
own formula agrees with SettleOn. Rosters (세부현황) are not filled: report generation is out of scope.
"""

from __future__ import annotations

import re
from decimal import Decimal

from ieqas.domain import Indicator
from ieqas.rules.loader import load_seed_cell_map

Cells = dict[tuple[str, str], object]


def cell_map(track: str, year: int = 2026) -> dict[str, tuple[str, dict[str, str]]]:
    out: dict[str, tuple[str, dict[str, str]]] = {}
    for r in load_seed_cell_map(year):
        if r["track"] == track:
            sheet, cells = out.setdefault(r["indicator"], (r["sheet_name"], {}))
            cells[f"{r['stage']}.{r['field']}"] = r["cell"]
    return out


def shift_row(cell: str, offset: int) -> str:
    col, row = re.fullmatch(r"([A-Z]+)(\d+)", cell).groups()
    return f"{col}{int(row) + offset}"


def _row(cell: str) -> int:
    return int(re.sub(r"\D", "", cell))


def outcome_cells(track: str, outcomes: dict, *, year: int = 2026, video30_text: str | None = None,
                  fill_review: bool = True) -> tuple[Cells, list[str]]:
    cmap = cell_map(track, year)
    values: Cells = {}
    warnings: list[str] = []
    for indicator, (sheet, cells) in cmap.items():
        outcome = outcomes.get(indicator)
        if outcome is None:
            continue
        if indicator == Indicator.VIDEO30:
            answer = outcome.after.detail.get("answer")
            if answer:
                values[(sheet, cells["input.exists"])] = answer
            if video30_text:
                values[(sheet, cells["input.rule_text"])] = video30_text
            continue
        for value in (outcome.before, outcome.after):
            stage = value.stage
            if value.status == "missing_input":
                continue
            if indicator == Indicator.LAW_EDU:
                values[(sheet, cells[f"{stage}.enrolled"])] = value.cells.get("enrolled", 0)
                first, last = cells[f"{stage}.program_first"], cells[f"{stage}.program_last"]
                name_first = cells[f"{stage}.program_name_first"]
                slots = _row(last) - _row(first) + 1
                programs = value.detail.get("programs", [])
                if len(programs) > slots:
                    warnings.append(f"법령교육 {stage}: 프로그램 {len(programs)}개 중 {slots}개 행만 서식에 있어 "
                                    f"나머지 인원을 마지막 행에 합쳤습니다")
                    head, tail = programs[:slots - 1], programs[slots - 1:]
                    programs = [*head, {"name": " 외 ".join([tail[0]["name"], f"{len(tail) - 1}개"]),
                                        "count": sum(p["count"] for p in tail)}]
                for i, p in enumerate(programs):
                    values[(sheet, shift_row(name_first, i))] = p["name"]
                    values[(sheet, shift_row(first, i))] = p["count"]
            elif indicator == Indicator.DROPOUT:
                values[(sheet, cells[f"{stage}.dropped"])] = value.cells["dropped"]
                values[(sheet, cells[f"{stage}.enrolled"])] = value.cells["enrolled"]
                if value.ratio is not None:
                    values[(sheet, cells[f"{stage}.rate"])] = value.ratio
                continue  # the C-1 sheet has no auto/review cells
            else:
                for name, number in value.cells.items():
                    key = f"{stage}.{name}"
                    if key in cells:
                        values[(sheet, cells[key])] = number
            review = cells.get(f"{stage}.review")
            if fill_review and review and value.ratio is not None:
                values[(sheet, review)] = value.ratio
    return values, warnings


def auto_cells(track: str, year: int = 2026) -> list[tuple[str, str, str, tuple[str, str], tuple[str, str] | None]]:
    """(indicator, stage, label, auto cell, check cell) for every formula result in the track's workbook."""
    out = []
    for indicator, (sheet, cells) in cell_map(track, year).items():
        for stage in ("before", "after"):
            auto = cells.get(f"{stage}.auto")
            if auto:
                check = cells.get(f"{stage}.check")
                out.append((indicator, stage, f"{sheet}!{auto}", (sheet, auto), (sheet, check) if check else None))
    return out


def as_number(value) -> Decimal | None:
    if value is None or isinstance(value, str | bool):
        return None
    return Decimal(repr(value)) if isinstance(value, float) else Decimal(value)
