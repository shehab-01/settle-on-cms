"""The IEQAS core (backend/ieqas) stays pure: no CMS, database or web-framework imports.

The CMS talks to the core through adapters (api/services); the core never reaches back. This keeps the
calculations testable without a database and identical to the parity-tested settleon-NRF engine.
"""

import ast
import sys
from pathlib import Path

IEQAS_DIR = Path(__file__).resolve().parents[1] / "ieqas"
THIRD_PARTY_ALLOWED = {"openpyxl", "yaml"}


def _top_level_imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_ieqas_imports_only_stdlib_and_allowed_libraries() -> None:
    offenders = []
    for path in sorted(IEQAS_DIR.rglob("*.py")):
        for name in sorted(_top_level_imports(path)):
            if name == "ieqas" or name in THIRD_PARTY_ALLOWED or name in sys.stdlib_module_names:
                continue
            offenders.append(f"{path.relative_to(IEQAS_DIR)} imports {name}")
    assert offenders == []
