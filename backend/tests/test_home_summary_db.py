"""GET /home/summary after WO v2.3: todo counts and 다음 조치 only; the 0–100 readiness score is gone (Phase 7)."""

from __future__ import annotations

import pytest

from tests.test_ieqas_recalc_db import make_school
from tests.test_ieqas_screens_db import api

pytestmark = pytest.mark.db


def test_home_summary_has_no_score(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        async with api(session, tenant) as client:
            res = await client.get("/home/summary")
            assert res.status_code == 200, res.text
            data = res.json()
            assert set(data) == {"eval_year", "next_actions", "todos"}
            assert set(data["todos"]) == {"visa", "lang", "lawedu", "docs"}
            assert data["eval_year"] == 2026

    run_db(body)
