"""Shared fixtures for the IEQAS calculation-core tests (ported from settleon-NRF).

These tests need no database. Tests marked ``libreoffice`` are skipped when soffice is not installed.
"""

from pathlib import Path

import pytest

from ieqas.forms import TEMPLATES_DIR as TEMPLATES

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def mapping_workbook_path() -> Path:
    """부록 A of the work order v2.3: the mapping workbook whose 'RuleEngine키' sheet the rule seed must reproduce."""
    matches = sorted(FIXTURES.glob("SettleOn_B안_매핑표*.xlsx"))
    assert matches, "mapping workbook missing from tests/fixtures"
    return matches[0]


@pytest.fixture(scope="session")
def template_path():
    def _path(track: str) -> Path:
        return TEMPLATES / f"{track}_2026.xlsx"

    return _path
