"""대학 검토 값 (X-05, api/services/ieqas_review.py) and the X-04 track previews (GET /ieqas/verdict?track=)
against Postgres. Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from api.services import ieqas_recalc
from api.services import ieqas_review as review
from models import AuditLog, ReviewValue, VerdictResult
from tests import ieqas_sample as sample
from tests.test_ieqas_recalc_db import make_school, write

pytestmark = pytest.mark.db

TUITION_BEFORE = sample.EXPECTED[("tuition", "before")]  # 97.22


def test_parse_value() -> None:
    assert review.parse_value("84.1") == Decimal("84.10")
    assert review.parse_value(" 1,084.66% ") == Decimal("1084.66")
    assert review.parse_value(84) == Decimal("84.00")
    assert review.parse_value("") is None and review.parse_value(None) is None
    for bad in ("84.665", "abc", "NaN", True, "99999999"):
        with pytest.raises(ValueError):
            review.parse_value(bad)


def test_review_values_match_at_two_decimals(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, sample.sample_data())
        await ieqas_recalc.recalculate(session, tenant)
        await review.put(session, tenant, "tuition", "before", str(TUITION_BEFORE), "검토 완료")
        await review.put(session, tenant, "tuition", "after", "84.10")

        stored = await review.load(session, tenant)
        assert set(stored) == {("tuition", "before"), ("tuition", "after")}
        before = review.body(stored[("tuition", "before")], TUITION_BEFORE)
        assert (before["value"], before["match"], before["note"], before["source"]) == \
            (str(TUITION_BEFORE), True, "검토 완료", "manual")
        assert review.body(stored[("tuition", "after")], TUITION_BEFORE)["match"] is False
        assert review.body(stored[("tuition", "after")], "84.095")["match"] is True  # the form's ROUND(…, 2)
        assert review.body(stored[("tuition", "after")], None)["match"] is None
        assert review.body(None, TUITION_BEFORE) is None

        await review.put(session, tenant, "tuition", "after", "84.20")  # replaces in place
        await review.put(session, tenant, "tuition", "after", "84.20")  # unchanged: no audit row
        await review.put(session, tenant, "tuition", "before", "")  # clears
        rows = (await session.scalars(select(ReviewValue).where(ReviewValue.tenant_id == tenant.id))).all()
        assert [(r.indicator, r.stage, r.value) for r in rows] == [("tuition", "after", Decimal("84.20"))]
        logs = (await session.scalars(select(AuditLog).where(
            AuditLog.tenant_id == tenant.id, AuditLog.action == "IEQAS_REVIEW_VALUE"))).all()
        assert len(logs) == 4

        other = await make_school(session)
        assert await review.load(session, other) == {}  # per school

    run_db(body)


def test_api(run_db) -> None:
    import httpx

    from api.deps import get_current_tenant_id, require_active
    from database import get_db
    from main import app

    async def body(session):
        tenant = await make_school(session)  # 모니터링
        await write(session, tenant, sample.sample_data())

        async def db():
            yield session

        app.dependency_overrides[get_db] = db
        app.dependency_overrides[get_current_tenant_id] = lambda: tenant.id
        app.dependency_overrides[require_active] = lambda: SimpleNamespace(id=None, tenant_id=tenant.id)
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
                put = await client.put("/ieqas/indicators/tuition/review", json={"stage": "before", "value": "97.22"})
                assert put.status_code == 200, put.text
                assert put.json()["before"]["review"]["match"] is True and put.json()["after"]["review"] is None
                bad = await client.put("/ieqas/indicators/tuition/review", json={"stage": "after", "value": "9.999"})
                assert bad.status_code == 422 and "둘째 자리" in bad.json()["detail"]
                assert (await client.put("/ieqas/indicators/video30/review",
                                         json={"stage": "before", "value": "1"})).status_code == 404
                assert (await client.put("/ieqas/indicators/tuition/review",
                                         json={"stage": "middle", "value": "1"})).status_code == 422

                # the screen shows the save reply as is: it must be the GET body, 명단 students included
                for key in review.INDICATORS:
                    saved = await client.put(f"/ieqas/indicators/{key}/review", json={"stage": "after", "value": "50"})
                    assert saved.status_code == 200, (key, saved.text)
                    loaded = (await client.get(f"/ieqas/indicators/{key}")).json()
                    assert saved.json() == loaded, key
                    assert loaded["students"] or not (loaded.get("rows") or loaded.get("attendance")), key
                assert (await client.get("/ieqas/indicators/tuition")).json()["students"]  # the sample has rows
                await client.put("/ieqas/indicators/tuition/review", json={"stage": "after", "value": ""})

                listed = (await client.get("/ieqas/indicators")).json()
                tuition = next(i for i in listed if i["indicator"] == "tuition")
                assert tuition["before"]["review"]["value"] == "97.22" and tuition["after"]["review"] is None
                detail = (await client.get("/ieqas/indicators/tuition")).json()
                assert detail["before"]["review"]["match"] is True

                own = (await client.get("/ieqas/verdict", params={"track": "monitoring"})).json()
                assert (own["track"], own["preview"], own["verdict"]) == ("monitoring", False, "pass")
                assert [i["indicator"] for i in own["indicators"]] == \
                    ["illegal_stay", "dropout", "tuition", "law_edu", "lang_new", "lang_enrolled"]

                survey = (await client.get("/ieqas/verdict", params={"track": "survey"})).json()
                assert (survey["track"], survey["preview"], survey["computed_at"]) == ("survey", True, None)
                keys = [i["indicator"] for i in survey["indicators"]]
                assert "dropout" not in keys and "video30" in keys
                tuition = next(i for i in survey["indicators"] if i["indicator"] == "tuition")
                assert tuition["before"]["review"]["match"] is True  # the same 대학 검토 값 on every tab

                new = (await client.get("/ieqas/verdict", params={"track": "new"})).json()
                assert (new["track"], new["preview"]) == ("new", True)
                assert (await client.get("/ieqas/verdict", params={"track": "other"})).status_code == 422
                assert "preview" not in (await client.get("/ieqas/verdict")).json()  # the old shape is kept
        finally:
            app.dependency_overrides.clear()

        stored = (await session.scalars(select(VerdictResult).where(VerdictResult.tenant_id == tenant.id))).all()
        assert [(v.track, v.verdict) for v in stored] == [("monitoring", "pass")]  # previews are never stored

        # a preview is what the school would get on that track
        twin = await make_school(session, track="new")
        await write(session, twin, sample.sample_data())
        calc = await ieqas_recalc.recalculate(session, twin)
        assert new["verdict"] == calc.verdict.verdict
        assert new["detail"]["counts"] == calc.verdict.as_detail()["counts"]

    run_db(body)
