"""Every WO §9 test case (TC-01~21) has a test named ``test_tcNN_*``, and docs/ieqas-test-cases.md lists each
case with tests that exist (the doc is outside backend/, so that half is skipped where only backend/ is mounted).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

TESTS = Path(__file__).parent
DOC = TESTS.parent.parent / "docs" / "ieqas-test-cases.md"
CASES = [f"{n:02d}" for n in range(1, 22)]


def _test_names() -> set[str]:
    names: set[str] = set()
    for path in TESTS.glob("test_*.py"):
        names |= set(re.findall(r"^(?:async )?def (test_tc\d\d_\w+)", path.read_text(encoding="utf-8"), re.M))
    return names


def test_every_case_has_a_test() -> None:
    covered = {name[len("test_tc"):len("test_tc") + 2] for name in _test_names()}
    assert [c for c in CASES if c not in covered] == []


def test_the_case_list_matches_the_tests() -> None:
    if not DOC.exists():
        pytest.skip("docs/ is not available here")
    text = DOC.read_text(encoding="utf-8")
    assert [c for c in CASES if f"| TC-{c} |" not in text] == []
    named = set(re.findall(r"`(test_tc\d\d_\w+)`", text))
    assert named - _test_names() == set()  # every test the doc names exists
    assert _test_names() - named == set()  # and every TC test is in the doc
