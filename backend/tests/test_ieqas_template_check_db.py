"""서식 자동값 대조 (WO-16): SettleOn fills each track's blank 02 template, LibreOffice recalculates it, and every
재단 양식 값 must equal SettleOn's. Through POST /ieqas/template-check.

Needs LibreOffice (skipped without it) and IEQAS_TEST_DATABASE_URL; each test is rolled back.
"""

from __future__ import annotations

import io
import zipfile
from decimal import Decimal

import pytest
from sqlalchemy import select

from api.services import ieqas_template_check as template_check
from ieqas.tools.libreoffice import find_soffice
from models import AuditLog
from tests import ieqas_sample as sample
from tests.test_ieqas_recalc_db import make_school, rich_data, write
from tests.test_ieqas_screens_db import api

pytestmark = [pytest.mark.db, pytest.mark.libreoffice]


@pytest.fixture(autouse=True)
def _needs_libreoffice():
    if find_soffice() is None:
        pytest.skip("LibreOffice soffice not found")


def test_all_three_tracks_match_the_official_formulas(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, rich_data())
        async with api(session, tenant) as client:
            r = await client.post("/ieqas/template-check")
            assert r.status_code == 200, r.text
            report = r.json()
            assert [t["track"] for t in report["tracks"]] == ["new", "monitoring", "survey"]
            for t in report["tracks"]:
                diffs = [row for row in t["rows"] if row["status"] == "diff"]
                assert diffs == [], (t["track"], diffs)
                assert t["counts"]["match"] > 0, t["track"]
                assert "workbook" not in t  # no server paths in the answer
            assert report["passed"] is True and report["diff"] == 0
            assert [t["own"] for t in report["tracks"]] == [False, True, False]

            r = await client.post("/ieqas/template-check?download=true", json={"tracks": ["monitoring"]})
            assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
            names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
            assert names == ["SettleOn_02_monitoring_2026.xlsx"]

            r = await client.post("/ieqas/template-check", json={"tracks": ["bogus"]})
            assert r.status_code == 422 and "알 수 없는 트랙" in r.json()["detail"]

        logs = (await session.scalars(select(AuditLog).where(
            AuditLog.tenant_id == tenant.id, AuditLog.action == "IEQAS_TEMPLATE_CHECK"))).all()
        assert len(logs) == 2
        assert all("서식 자동값 대조" in log.meta["summary"] for log in logs)

    run_db(body)


def test_a_value_that_differs_from_the_form_formula_is_reported(run_db, monkeypatch) -> None:
    """If SettleOn's ratio were not what the 재단's formula gives for the same counts, the row shows it."""
    real = template_check.calculate

    def off(data, ctx):
        calc = real(data, ctx)
        value = calc.outcomes["tuition"].before
        value.ratio = value.ratio + Decimal("0.5")
        return calc

    monkeypatch.setattr(template_check, "calculate", off)

    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, sample.sample_data())
        async with api(session, tenant) as client:
            report = (await client.post("/ieqas/template-check", json={"tracks": ["monitoring"]})).json()
        assert report["passed"] is False and report["diff"] >= 1
        diffs = [row for row in report["tracks"][0]["rows"] if row["status"] == "diff"]
        assert [(d["indicator"], d["stage"]) for d in diffs] == [("tuition", "before")]

    run_db(body)
