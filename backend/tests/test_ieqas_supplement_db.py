"""보완 입력 (WO-18, api/services/ieqas_supplement.py, /ieqas/missing and /ieqas/supplement) against Postgres.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import select, update

from api.services import ieqas_recalc
from api.services import ieqas_supplement as supplement
from models import AuditLog, LawEducationSession, Student, TuitionRecord
from tests import ieqas_sample as sample
from tests.test_ieqas_recalc_db import make_school, write

pytestmark = pytest.mark.db

OLD = sample.student_no(sample.N - 1)  # admitted 2024: in every population


async def gappy_school(session):
    """The sample school with three blanks: a 환불여부, a 과정구분 and a 교육시간."""
    tenant = await make_school(session)
    await write(session, tenant, sample.sample_data())
    await session.execute(update(TuitionRecord).where(TuitionRecord.tenant_id == tenant.id,
                                                      TuitionRecord.student_no == sample.student_no(0))
                          .values(refunded=None))
    await session.execute(update(Student).where(Student.tenant_id == tenant.id, Student.student_no == OLD)
                          .values(degree_program=None))
    await session.execute(update(LawEducationSession).where(LawEducationSession.tenant_id == tenant.id)
                          .values(minutes=None, hours=None))
    await session.flush()
    return tenant


def test_missing_lists_items_with_their_indicators(run_db) -> None:
    async def body(session):
        tenant = await gappy_school(session)
        out = await supplement.missing(session, tenant)
        items = {(i["source"], i["field"], i["student_no"] or i["program_id"]): i for i in out["items"]}
        assert set(items) == {("1", "program_level", OLD), ("6", "refunded", sample.student_no(0)),
                              ("9", "minutes", "P1")}
        assert items[("1", "program_level", OLD)]["indicators"] == ["tuition", "law_edu", "lang_enrolled"]
        assert items[("6", "refunded", sample.student_no(0))]["semester"] == "2025-2"
        assert out["by_indicator"] == {"tuition": 2, "law_edu": 2, "lang_enrolled": 1}

        calc = await ieqas_recalc.recalculate(session, tenant)
        assert calc.outcomes["tuition"].after.status == "missing_input"
        assert calc.verdict.verdict == "incomplete"  # 3 of the 4 core indicators are open

    run_db(body)


def test_supplement_fills_items_and_the_verdict_settles(run_db) -> None:
    async def body(session):
        tenant = await gappy_school(session)
        n = await supplement.apply(session, tenant, [
            {"source": "6", "field": "refunded", "value": "N", "student_no": sample.student_no(0), "semester": "2025-2"},
            {"source": "1", "field": "program_level", "value": "학부", "student_no": OLD},
            {"source": "9", "field": "minutes", "value": "60", "program_id": "P1"},
        ])
        assert n == 3
        assert (await supplement.missing(session, tenant))["count"] == 0
        calc = await ieqas_recalc.recalculate(session, tenant)
        assert calc.verdict.verdict == "pass"
        level = await session.scalar(select(Student.degree_program).where(
            Student.tenant_id == tenant.id, Student.student_no == OLD))
        assert level == "UNDERGRAD"  # stored as the CMS code
        logs = (await session.scalars(select(AuditLog).where(AuditLog.tenant_id == tenant.id,
                                                              AuditLog.action == "IEQAS_SUPPLEMENT"))).all()
        assert {tuple(log.meta["after"]) for log in logs} == {("refunded",), ("degree_program",), ("minutes",)}

    run_db(body)


def test_supplement_is_all_or_nothing(run_db) -> None:
    async def body(session):
        tenant = await gappy_school(session)
        with pytest.raises(supplement.SupplementError) as err:
            await supplement.apply(session, tenant, [
                {"source": "6", "field": "refunded", "value": "N", "student_no": sample.student_no(0),
                 "semester": "2025-2"},
                {"source": "1", "field": "program_level", "value": "고등학교", "student_no": OLD},
                {"source": "1", "field": "name", "value": "x", "student_no": OLD},
                {"source": "6", "field": "refunded", "value": "N", "student_no": "NOPE", "semester": "2025-2"},
                {"source": "9", "field": "minutes", "value": None, "program_id": "P1"},
                {"source": "10", "field": "semester", "value": "1"},
            ])
        messages = [p["message"] for p in err.value.problems]
        assert [p["index"] for p in err.value.problems] == [1, 2, 3, 4, 5]
        assert "과정구분" in messages[0] and "보완 입력할 수 없는 항목" in messages[1]
        assert "대상을 찾을 수 없습니다" in messages[2] and "값을 입력하세요" in messages[3]
        assert "대학 기준 설정에서" in messages[4]
        assert (await supplement.missing(session, tenant))["count"] == 3  # the valid first item was not applied

    run_db(body)


def test_api(run_db) -> None:
    import httpx

    from api.deps import get_current_tenant_id, require_active
    from database import get_db
    from main import app

    async def body(session):
        tenant = await gappy_school(session)

        async def db():
            yield session

        app.dependency_overrides[get_db] = db
        app.dependency_overrides[get_current_tenant_id] = lambda: tenant.id
        app.dependency_overrides[require_active] = lambda: SimpleNamespace(id=None, tenant_id=tenant.id)
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
                listed = (await client.get("/ieqas/missing")).json()
                assert listed["count"] == 3 and listed["fields"]["6"]["refunded"] == "환불여부"
                bad = await client.post("/ieqas/supplement", json={"items": [
                    {"source": "6", "field": "refunded", "value": "N", "student_no": "NOPE", "semester": "2025-2"}]})
                assert bad.status_code == 422 and bad.json()["detail"]["problems"][0]["index"] == 0
                assert (await client.post("/ieqas/supplement", json={"items": []})).status_code == 422
                done = await client.post("/ieqas/supplement", json={"items": [
                    {"source": "6", "field": "refunded", "value": "N", "student_no": sample.student_no(0),
                     "semester": "2025-2"},
                    {"source": "1", "field": "program_level", "value": "학부", "student_no": OLD},
                    {"source": "9", "field": "minutes", "value": 60, "program_id": "P1"}]})
                assert done.status_code == 200, done.text
                assert (done.json()["updated"], done.json()["count"]) == (3, 0)
                assert done.json()["ieqas"] == {"ok": True, "verdict": "pass", "label": "인증 유지 요건 충족 (예상)"}
        finally:
            app.dependency_overrides.clear()

    run_db(body)
