"""학생 추가 / 정보 수정 (api/routers/students.py): the same choices as form (1), and the indicators follow at once.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from api.services import ieqas_recalc
from models import Student, VerdictResult
from tests.test_year_view_db import client_of, full_school

pytestmark = pytest.mark.db


async def _same(session, tenant) -> bool:
    """The stored judgment is what a calculation gives now."""
    stored = await session.scalar(select(VerdictResult).where(
        VerdictResult.tenant_id == tenant.id, VerdictResult.eval_year == 2026).execution_options(populate_existing=True))
    now = (await ieqas_recalc.compute(session, tenant)).verdict
    return (stored.verdict, stored.detail) == (now.verdict, json.loads(json.dumps(ieqas_recalc.jsonable(now.as_detail()))))


def test_an_edit_recalculates(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        enrolled = list(await session.scalars(select(Student).where(
            Student.tenant_id == tenant.id, Student.academic_status == "ENROLLED").order_by(Student.student_no)))
        s, others = enrolled[0], [e.student_no for e in enrolled[1:]]
        before = (await session.scalar(select(VerdictResult.detail).where(VerdictResult.tenant_id == tenant.id)))
        async with client_of(session, tenant) as client:
            url = f"/students/{s.student_no}"
            r = await client.patch(url, json={"academic_status": "EXPELLED"})
            assert r.status_code == 422 and "학적변동일" in r.json()["detail"]
            await session.refresh(s)
            r = await client.patch(url, json={"academic_status": "WITHDRAWN", "status_changed_on": "2025-03-10"})
            assert r.status_code == 200, r.text
            assert r.json()["recalc"] == "ok" and r.json()["status_changed_on"] == "2025-03-10"
            for no in others:
                r = await client.patch(f"/students/{no}", json={"academic_status": "WITHDRAWN",
                                                                "status_changed_on": "2025-03-10"})
                assert r.json()["recalc"] == "ok"
            assert await _same(session, tenant)
            assert await session.scalar(select(VerdictResult.detail).where(VerdictResult.tenant_id == tenant.id)) != before
            detail = (await client.get(f"{url}/detail")).json()["basic"]
            assert (detail["academic_status"], detail["status_changed_on"]) == ("WITHDRAWN", "2025-03-10")

    run_db(body)


def test_every_choice_of_form1_can_be_saved(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            for i, degree in enumerate(("UNDERGRAD", "ASSOCIATE", "MASTERS", "DOCTORAL", "INTEGRATED", "PRO_TECH_MASTER")):
                r = await client.post("/students", json={"id": f"NEW{i}", "name": "학생", "degree_program": degree})
                assert r.status_code == 201 and r.json()["recalc"] == "ok", r.text
            for status in ("LEAVE", "WITHDRAWN", "EXPELLED", "GRADUATED", "COMPLETED"):
                r = await client.patch("/students/NEW0", json={"academic_status": status, "status_changed_on": "2026-02-20"})
                assert r.status_code == 200, r.text
            assert await _same(session, tenant)
            assert (await client.patch("/students/NEW0", json={"academic_status": "GONE"})).status_code == 422

    run_db(body)


def test_a_date_that_was_already_blank_does_not_stop_another_edit(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        session.add(Student(tenant_id=tenant.id, student_no="OLD1", name="학생", academic_status="LEAVE"))
        await session.flush()
        async with client_of(session, tenant) as client:
            r = await client.patch("/students/OLD1", json={"phone": "02-000-0000", "academic_status": "LEAVE",
                                                           "status_changed_on": None})
            assert r.status_code == 200, r.text

    run_db(body)
