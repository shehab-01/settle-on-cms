"""Formula guard: each official 02 template must contain exactly the formula the engine implements,
at the cell the form cell map says. If NRF changes a template, this fails before any value drifts."""

import pytest

from ieqas.calc import formulas as F
from ieqas.rules.loader import load_seed_cell_map
from ieqas.tools.workbook import read_formulas

CELLS = load_seed_cell_map(2026)


def cellmap(track: str, indicator: str) -> tuple[str, dict[str, str]]:
    rows = [r for r in CELLS if r["track"] == track and r["indicator"] == indicator]
    return rows[0]["sheet_name"], {f"{r['stage']}.{r['field']}": r["cell"] for r in rows}


def stage_cells(cells: dict[str, str], stage: str) -> dict[str, str]:
    return {k.split(".", 1)[1]: v for k, v in cells.items() if k.startswith(stage + ".")}


EXPECTED = {
    ("tuition", "before"): F.TUITION_EXCEL,
    ("tuition", "after"): F.TUITION_EXCEL,
    ("law_edu", "before"): F.LAW_RATE_EXCEL,
    ("law_edu", "after"): F.LAW_RATE_EXCEL,
    ("lang_new", "before"): F.LANG_NEW_BEFORE_EXCEL,
    ("lang_new", "after"): F.LANG_AFTER_EXCEL,
    ("lang_enrolled", "before"): F.LANG_ENR_BEFORE_EXCEL,
    ("lang_enrolled", "after"): F.LANG_AFTER_EXCEL,
}
CASES = sorted({(r["track"], r["indicator"]) for r in CELLS if r["indicator"] in {"tuition", "law_edu", "lang_new",
                                                                                   "lang_enrolled"}})


@pytest.mark.parametrize(("track", "indicator"), CASES)
@pytest.mark.parametrize("stage", ["before", "after"])
def test_auto_value_formula_matches_engine(template_path, track: str, indicator: str, stage: str) -> None:
    sheet, cells = cellmap(track, indicator)
    sc = stage_cells(cells, stage)
    expected = EXPECTED[(indicator, stage)].format(**sc)
    check = F.CHECK_EXCEL.format(auto=sc["auto"], review=sc["review"])
    found = read_formulas(template_path(track), [(sheet, sc["auto"]), (sheet, sc["check"])])
    assert found[(sheet, sc["auto"])] == expected
    assert found[(sheet, sc["check"])] == check


@pytest.mark.parametrize("track", ["new", "monitoring", "survey"])
@pytest.mark.parametrize("stage", ["before", "after"])
def test_law_participant_sum_formula(template_path, track: str, stage: str) -> None:
    sheet, cells = cellmap(track, "law_edu")
    sc = stage_cells(cells, stage)
    found = read_formulas(template_path(track), [(sheet, sc["sum"])])
    assert found[(sheet, sc["sum"])] == F.LAW_SUM_EXCEL.format(first=sc["program_first"], last=sc["program_last"])


@pytest.mark.parametrize("track", ["new", "monitoring"])
def test_dropout_rate_is_typed_not_computed(template_path, track: str) -> None:
    """C-1 has no formula: the engine uses the 01 reports' rounding rule (3rd decimal, half-up)."""
    sheet, cells = cellmap(track, "dropout")
    found = read_formulas(template_path(track), [(sheet, cells["before.rate"]), (sheet, cells["after.rate"])])
    assert all(v is None or not str(v).startswith("=") for v in found.values())


def test_cell_map_sheet_names_exist(template_path) -> None:
    import openpyxl

    for track in ("new", "monitoring", "survey"):
        names = set(openpyxl.load_workbook(template_path(track), read_only=True).sheetnames)
        used = {r["sheet_name"] for r in CELLS if r["track"] == track}
        assert used <= names, used - names
