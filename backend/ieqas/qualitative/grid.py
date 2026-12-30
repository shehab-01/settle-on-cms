"""A table of a 정성 text as 한글 needs it: every place of the grid belongs to exactly one cell.

A browser forgives a table with short rows, spans that run into each other and rows that hold nothing of their own;
한글 calls such a file damaged.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Cell:
    row: int
    col: int
    rows: int = 1
    cols: int = 1
    header: bool = False
    content: list[dict] = field(default_factory=lambda: [{"type": "paragraph"}])


@dataclass(frozen=True)
class Grid:
    rows: int
    cols: int
    cells: list[Cell]  # by row and column


def grid(table: dict) -> Grid:
    """The cells where a browser puts them, with an empty one in every gap."""
    source = table.get("content", [])
    taken: set[tuple[int, int]] = set()
    cells: list[Cell] = []
    for r, tr in enumerate(source):
        col = 0
        for tc in tr.get("content", ()):
            while (r, col) in taken:
                col += 1
            rows = min(tc["attrs"]["rowspan"], len(source) - r)
            cols = 1
            while cols < tc["attrs"]["colspan"] and (r, col + cols) not in taken:
                cols += 1
            taken |= {(r + i, col + j) for i in range(rows) for j in range(cols)}
            cells.append(Cell(r, col, rows, cols, tc["type"] == "tableHeader", tc["content"]))
            col += cols
    # a row or a column where no cell begins only makes the ones before it longer
    for start, length in (("row", "rows"), ("col", "cols")):
        begins = sorted({getattr(c, start) for c in cells})
        for cell in cells:
            first, end = getattr(cell, start), getattr(cell, start) + getattr(cell, length)
            setattr(cell, start, begins.index(first))
            setattr(cell, length, sum(1 for b in begins if first <= b < end))
    rows, cols = len({c.row for c in cells}), len({c.col for c in cells})
    covered = {(c.row + i, c.col + j) for c in cells for i in range(c.rows) for j in range(c.cols)}
    cells += [Cell(r, c) for r in range(rows) for c in range(cols) if (r, c) not in covered]
    cells.sort(key=lambda c: (c.row, c.col))
    return Grid(rows, cols, cells)
