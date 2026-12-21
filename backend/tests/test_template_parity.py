"""Parity: the engine's value must equal what the official 02 template computes (LibreOffice recalculation),
to 2 decimal places, for every scenario. Skipped when LibreOffice is not installed."""

from decimal import Decimal

import pytest

from ieqas.tools.libreoffice import find_soffice
from tests.parity import run_parity
from tests.parity_scenarios import all_scenarios

pytestmark = pytest.mark.libreoffice

SCENARIOS = all_scenarios()


@pytest.fixture(scope="module")
def recalculated(tmp_path_factory) -> dict[str, Decimal | None]:
    if find_soffice() is None:
        pytest.skip("LibreOffice soffice not found")
    return run_parity(SCENARIOS, tmp_path_factory.mktemp("parity"))


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s.id for s in SCENARIOS])
def test_engine_matches_template(recalculated, scenario) -> None:
    template_value = recalculated[scenario.id]
    if scenario.expected is None:
        assert template_value is None, f"template computed {template_value}, engine says not computable"
    else:
        assert template_value is not None, "template shows an error"
        assert template_value.quantize(Decimal("0.01")) == scenario.expected
