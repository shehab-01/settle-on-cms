"""The 명단·알림 screens read the v2.3 calculation (decision #126), and the v2.2 recalc no longer runs."""

from __future__ import annotations

import dataclasses
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from ieqas.calc.dropout import DropoutClaimIn
from ieqas.domain import EnrollmentStatus
from models.domain import VisaRecord
from models.rule_engine import IndicatorResult
from tests.test_ieqas_recalc_db import make_school, rich_data, write
from tests.test_ieqas_screens_db import api

pytestmark = pytest.mark.db


def _school_data():
    """rich_data with: S02 without a score (fails 신입 and 재학), S07 자퇴 in the window with a 소명 (code 2),
    S01's 2025-2 scholarship at 3.5M of 4M (실부담률 12.5%), and everyone 베트남 but S07 (몽골)."""
    data = rich_data()
    for no, s in data.students.items():
        data.students[no] = dataclasses.replace(s, nationality="몽골" if no == "S07" else "베트남")
    data.scores = [sc for sc in data.scores if sc.student_no != "S02"]
    data.students["S07"] = dataclasses.replace(data.students["S07"], enrollment_status=EnrollmentStatus.WITHDRAWN,
                                               status_changed_on=date(2025, 9, 1))
    data.claims_dropout = [DropoutClaimIn("S07", 2, term="2025-2", has_evidence=True)]
    data.tuition[1] = dataclasses.replace(data.tuition[1], scholarship_amount=3_500_000)
    return data


def test_lists_follow_the_v23_calculation(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, _school_data())
        async with api(session, tenant) as client:
            dropped = (await client.get("/dropout/list")).json()
            lang = (await client.get("/language/list")).json()
            law = (await client.get("/law-education/list")).json()
            overaid = (await client.get("/tuition/list")).json()
            nations = (await client.get("/nation/analysis")).json()
            nation_summary = (await client.get("/nation/summary")).json()
            targets = (await client.get("/targets")).json()
            home = (await client.get("/home/summary")).json()

        assert [(r["id"], r["reason"], r["date"]) for r in dropped] == [("S07", "자퇴", "2025.09.01")]
        assert dropped[0]["claim"].endswith("· 2")

        assert sorted((r["id"], r["type"]) for r in lang) == [("S02", "신입생"), ("S02", "재학생")]
        assert all(r["reason"] and not r["hasScore"] for r in lang)
        assert targets["lang"] == {"total": 1, "new": 1, "enrolled": 1, "below": 0, "no_score": 1}
        assert home["todos"]["lang"] == targets["lang"]["total"]  # the home card and the list agree

        assert len(law) == targets["law_unfinished"] == home["todos"]["lawedu"]
        assert all(not r["completed"] and r["reason"] for r in law)

        assert [(r["id"], r["semester"], r["burden"]) for r in overaid] == [("S01", "2025-2", 13)]
        assert targets["tuition"]["30"] == 1

        # 국적 counts are 재적 students (decision #127): S07 left, so 몽골 has no 재적 student but keeps its dropout
        assert (nation_summary["total"], [(n["nation"], n["count"]) for n in nation_summary["by_nation"]]) == (
            9, [("베트남", 9)])
        assert [(r["nation"], r["count"], r["illegal"], r["dropout"]) for r in nations] == [
            ("베트남", "9명", "11.1%", "0.0%"), ("몽골", "0명", "-", "100.0%")]
        assert [n["nation"] for n in targets["nations"]] == ["베트남"]

    run_db(body)


def test_visa_lists_show_expired_visas(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, rich_data())
        today = date.today()
        for no, days in (("S03", -5), ("S04", 10), ("S05", 45), ("S06", 80), ("S08", 400)):
            session.add(VisaRecord(tenant_id=tenant.id, student_no=no, visa_type="D-2-2",
                                   expiry_date=today + timedelta(days=days)))
        await session.flush()
        async with api(session, tenant) as client:
            expire = (await client.get("/visa/expire")).json()
            extension = (await client.get("/visa/extension")).json()
            risk = (await client.get("/illegal-stay/risk")).json()
            report = (await client.get("/illegal-stay/report")).json()
            targets = (await client.get("/targets")).json()

        assert [(r["id"], r["dday"]) for r in expire] == [("S03", -5), ("S04", 10), ("S05", 45), ("S06", 80)]
        assert (extension["expired"], extension["notApplied"]) == (1, 3)
        assert targets["visa"] == {"expired": 1, "d30": 1, "d60": 1, "d90": 1}
        by_id = {r["id"]: r["status"]["label"] for r in risk}
        assert by_id["S03"].startswith("체류기간 경과") and by_id["S04"].startswith("체류만료임박")
        assert by_id["S09"] == "불법체류확정" and "S06" not in by_id  # 60-day window
        assert [(r["id"], r["status"]["label"]) for r in report] == [("S09", "학적 처리 대기")]
        assert targets["illegal"] == 1

    run_db(body)


def test_v22_recalc_no_longer_runs(run_db) -> None:
    """Saving settings and POST /admin/recalc-all write the v2.3 results only (no yearly stage-NULL rows)."""

    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, rich_data())
        async with api(session, tenant) as client:
            saved = await client.put("/tenant/config", json={"name": "테스트대학교"})
            ran = await client.post("/admin/recalc-all")
        assert saved.status_code == 200 and set(saved.json()) == {"config", "ieqas"}
        assert ran.status_code == 200 and ran.json()["ieqas"]["ok"] is True
        stale = await session.scalar(select(func.count()).select_from(IndicatorResult).where(
            IndicatorResult.tenant_id == tenant.id, IndicatorResult.stage.is_(None)))
        fresh = await session.scalar(select(func.count()).select_from(IndicatorResult).where(
            IndicatorResult.tenant_id == tenant.id, IndicatorResult.stage == "after"))
        assert stale == 0 and fresh > 0

    run_db(body)
