"""WO-V7: the popups show the official form's own words. Every text in frontend/src/data/official-text.json must be
in the workbook as is; only spaces and line breaks (and the leading ':' of a guide line) may differ."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from openpyxl import load_workbook

from ieqas.domain import CLAIM_CODES

BACKEND = Path(__file__).resolve().parents[1]
TEXTS = BACKEND.parent / "frontend" / "src" / "data" / "official-text.json"

pytestmark = pytest.mark.skipif(not TEXTS.exists(), reason="the frontend is not next to the backend here")


def squeeze(text: str) -> str:
    return re.sub(r"\s+", "", text)


@pytest.fixture(scope="module")
def texts() -> dict:
    return json.loads(TEXTS.read_text(encoding="utf-8"))


def test_texts_are_the_forms_own_words(texts) -> None:
    wb = load_workbook(BACKEND / "ieqas/forms/templates/monitoring_2026.xlsx", read_only=True, data_only=True)
    cells = {squeeze(v) for ws in wb.worksheets for row in ws.iter_rows(values_only=True) for v in row
             if isinstance(v, str)}
    wb.close()
    changed = [(key, line) for key, t in texts.items() if not t.get("handbook")
               for line in t["lines"] if not any(squeeze(line) in c for c in cells)]
    assert changed == []
    assert [k for k, t in texts.items() if t.get("handbook")] == ["law.leavers"]  # from the 편람, given in WO-V9


def test_every_claim_code_has_a_text_and_a_source(texts) -> None:
    for prefix, indicator in (("new", "lang_new"), ("enrolled", "lang_enrolled")):
        assert {f"{prefix}.claim.{code}" for code in CLAIM_CODES[indicator]} <= set(texts)
    assert all(t["lines"] and t["source"] for t in texts.values())
