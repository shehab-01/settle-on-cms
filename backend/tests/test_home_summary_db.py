"""GET /home/summary after WO v2.3: todo counts and 다음 조치 only; the 0–100 readiness score is gone (Phase 7)."""

from __future__ import annotations

import pytest

from tests.test_ieqas_recalc_db import make_school, rich_data, write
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
            assert set(data["todos"]) == {"visa", "lang", "lawedu", "docs", "risk"}
            assert data["todos"]["lang"] is None and data["todos"]["lawedu"] is None  # no data yet
            assert data["eval_year"] == 2026

    run_db(body)


def test_home_counts_follow_the_v23_calculation(run_db) -> None:
    """법령 미이수 = population − completed; 언어 미충족 counts a 신입 failing both indicators once; the bell's
    language alert follows the 소명 후 judgment."""

    async def body(session):
        tenant = await make_school(session)
        data = rich_data()
        data.scores = [sc for sc in data.scores if sc.student_no != "S02"]  # a 신입 with no score: fails 신입 and 재학
        await write(session, tenant, data)
        async with api(session, tenant) as client:
            home = (await client.get("/home/summary")).json()
            bell = (await client.get("/notifications")).json()
        assert home["todos"]["lawedu"] == 1  # 5 of 6 completed P1
        assert home["todos"]["lang"] == 1  # S02, once
        assert home["todos"]["risk"] == 1  # S09: 불법체류 확인
        assert "언어능력 미충족 1명 개선 필요" in [a["label"] for a in home["next_actions"]]
        assert "lang" not in [n["id"] for n in bell]  # 신입 3/4, 재학 9/10: both met

        failing = await make_school(session)
        data = rich_data()
        data.scores = []
        await write(session, failing, data)
        async with api(session, failing) as client:
            home = (await client.get("/home/summary")).json()
            bell = (await client.get("/notifications")).json()
        # all 10 but S06 (재학 소명 ③ covers its only population); S00's 신입 소명 ① leaves its 재학 open
        assert home["todos"]["lang"] == 9
        assert "lang" in [n["id"] for n in bell]

    run_db(body)
