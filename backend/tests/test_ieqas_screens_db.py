"""What the v2.3 screens read (Phase 5) against Postgres: the 대학 기준 설정 fields of /tenant/config and the
명단 data of /ieqas/indicators/{key}. Run with IEQAS_TEST_DATABASE_URL set; each test is rolled back.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from models import AuditLog
from tests import ieqas_sample as sample
from tests.test_ieqas_recalc_db import make_school, write

pytestmark = pytest.mark.db


@asynccontextmanager
async def api(session, tenant):
    import httpx

    from api.deps import get_current_tenant_id, require_active
    from database import get_db
    from main import app

    async def db():
        yield session

    app.dependency_overrides[get_db] = db
    app.dependency_overrides[get_current_tenant_id] = lambda: tenant.id
    app.dependency_overrides[require_active] = lambda: SimpleNamespace(id=None, tenant_id=tenant.id)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def test_settings_read_and_save_the_v23_fields(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, sample.sample_data())
        async with api(session, tenant) as client:
            config = (await client.get("/tenant/config")).json()
            assert (config["track"], config["sido"], config["is_capital"]) == ("monitoring", "서울특별시", True)
            assert config["tuition_basis_option"] == "option1" and len(config["sido_choices"]) == 17

            saved = await client.put("/tenant/config", json={
                "track": "survey", "sido": "부산광역시", "law_basis_option": "option2", "law_exclude_leavers": True,
                "total_foreign_count": 120, "enrolled_foreign_count": None})
            assert saved.status_code == 200, saved.text
            out = saved.json()["config"]
            assert (out["track"], out["certification_status"], out["region"], out["is_capital"]) == \
                ("survey", "NOT_CERTIFIED", "NON_METRO", False)
            assert (out["law_basis_option"], out["law_exclude_leavers"], out["total_foreign_count"]) == \
                ("option2", True, 120)
            assert out["enrolled_foreign_count"] is None  # null clears
            assert saved.json()["ieqas"]["ok"] is True

            verdict = (await client.get("/ieqas/verdict")).json()
            assert verdict["track"] == "survey"  # recalculated on the new track

            back = await client.put("/tenant/config", json={"track": "monitoring"})
            assert back.json()["config"]["certification_status"] == "CERTIFIED"
            for bad in ({"track": "other"}, {"sido": "서울"}, {"tuition_basis_option": "option3"},
                        {"total_foreign_count": -1}):
                assert (await client.put("/tenant/config", json=bad)).status_code == 422, bad

        logs = (await session.scalars(select(AuditLog).where(
            AuditLog.tenant_id == tenant.id, AuditLog.action == "TENANT_CONFIG_UPDATE"))).all()
        assert len(logs) == 2
        first = next(log for log in logs if "sido" in log.meta["after"])
        assert first.meta["before"]["track"] == "monitoring" and first.meta["after"]["track"] == "survey"

    run_db(body)


def test_indicator_details_carry_the_roster_columns(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, sample.sample_data())
        async with api(session, tenant) as client:
            tuition = (await client.get("/ieqas/indicators/tuition")).json()
            row = tuition["rows"][0]
            assert row["paid_date"] is not None and "scholarship_amount" in row and "scholarship_paid_date" in row
            assert tuition["students"][row["student_no"]]["name"]
            assert set(tuition["students"]) == {r["student_no"] for r in tuition["rows"]}

            law = (await client.get("/ieqas/indicators/law_edu")).json()
            assert len(law["attendance"]) == law["before"]["numerator"]
            assert all(a["counted_before"] and a["reasons"] == [] for a in law["attendance"])
            assert set(law["students"]) == {a["student_no"] for a in law["attendance"]}

            lang = (await client.get("/ieqas/indicators/lang_enrolled")).json()
            assert all(r["test_date"] for r in lang["rows"] if r["met_by"])
            assert lang["students"][lang["rows"][0]["student_no"]]["enrollment_status"] == "재학"

    run_db(body)
