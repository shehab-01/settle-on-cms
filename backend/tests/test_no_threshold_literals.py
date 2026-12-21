"""WO-03 완료 기준: no threshold literals in calculation code — numbers come from rule_configs."""

import ast
from pathlib import Path

CALC_DIR = Path(__file__).resolve().parents[1] / "ieqas" / "calc"
ALLOWED = {0, 1, 100}  # identity values and the percent factor of the template formulas


def test_calc_modules_have_no_numeric_literals_beyond_identity_and_percent() -> None:
    offenders = []
    for path in sorted(CALC_DIR.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
                    and not isinstance(node.value, bool) and node.value not in ALLOWED):
                offenders.append(f"{path.name}:{node.lineno} → {node.value!r}")
    assert offenders == []
