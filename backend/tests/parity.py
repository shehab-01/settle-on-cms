"""Shared machinery for LibreOffice parity tests: fill 02 templates with scenarios, recalculate, read results.

A scenario is one set of aggregate inputs for one (track, indicator, stage) plus the value the engine computed.
Scenarios are packed so each filled workbook carries one scenario per (indicator, stage) slot, then all
workbooks are recalculated in a single soffice run.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from ieqas.forms import TEMPLATES_DIR as TEMPLATES
from ieqas.rules.loader import load_seed_cell_map
from ieqas.tools.libreoffice import recalculate
from ieqas.tools.workbook import as_decimal, fill, read_values

CELLS = load_seed_cell_map(2026)


@dataclass(frozen=True)
class Scenario:
    id: str
    track: str
    indicator: str  # tuition | law_edu | lang_new | lang_enrolled
    stage: str  # before | after
    inputs: dict = field(hash=False)
    expected: Decimal | None = field(hash=False, default=None)


def cellmap(track: str, indicator: str) -> tuple[str, dict[str, str]]:
    rows = [r for r in CELLS if r["track"] == track and r["indicator"] == indicator]
    return rows[0]["sheet_name"], {f"{r['stage']}.{r['field']}": r["cell"] for r in rows}


def _shift_row(cell: str, offset: int) -> str:
    col, row = re.fullmatch(r"([A-Z]+)(\d+)", cell).groups()
    return f"{col}{int(row) + offset}"


def scenario_cells(s: Scenario) -> tuple[dict[tuple[str, str], int], tuple[str, str]]:
    sheet, cells = cellmap(s.track, s.indicator)
    values: dict[tuple[str, str], int] = {}
    if s.indicator == "law_edu":
        values[(sheet, cells[f"{s.stage}.enrolled"])] = s.inputs["enrolled"]
        first = cells[f"{s.stage}.program_first"]
        last_row = int(re.sub(r"\D", "", cells[f"{s.stage}.program_last"]))
        slots = last_row - int(re.sub(r"\D", "", first)) + 1
        programs = list(s.inputs["programs"])
        if len(programs) > slots:
            raise ValueError(f"{s.id}: form has {slots} program rows")
        for i in range(slots):
            values[(sheet, _shift_row(first, i))] = programs[i] if i < len(programs) else 0
    else:
        for name, value in s.inputs.items():
            values[(sheet, cells[f"{s.stage}.{name}"])] = value
    return values, (sheet, cells[f"{s.stage}.auto"])


def run_parity(scenarios: list[Scenario], workdir: Path) -> dict[str, Decimal | None]:
    """Return LibreOffice's value of the auto cell for each scenario id."""
    by_track: dict[str, dict[tuple[str, str], list[Scenario]]] = defaultdict(lambda: defaultdict(list))
    for s in scenarios:
        by_track[s.track][(s.indicator, s.stage)].append(s)

    jobs: list[tuple[Path, list[tuple[Scenario, tuple[str, str]]]]] = []
    for track, slots in by_track.items():
        for i in range(max(len(v) for v in slots.values())):
            values: dict = {}
            reads = []
            for queue in slots.values():
                if i < len(queue):
                    cells, auto = scenario_cells(queue[i])
                    values.update(cells)
                    reads.append((queue[i], auto))
            path = fill(TEMPLATES / f"{track}_2026.xlsx", workdir / "in" / f"{track}_{i:03d}.xlsx", values)
            jobs.append((path, reads))

    outputs = recalculate([p for p, _ in jobs], workdir / "out")
    results: dict[str, Decimal | None] = {}
    for out, (_, reads) in zip(outputs, jobs, strict=True):
        got = read_values(out, [auto for _, auto in reads])
        for scenario, auto in reads:
            results[scenario.id] = as_decimal(got[auto])  # '#DIV/0!' and other errors read as None
    return results
