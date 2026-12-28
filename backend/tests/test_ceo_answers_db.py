"""The CEO's answers of 2026-12-24 through the services (decision #135): what the 확정 card warns about, what 보완 입력
lists and keeps, and the 어학연수 수료일 on the 소명 screen.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import select

from api.services import ieqas_supplement as supplement
from api.services import ieqas_upload as up
from models import DomesticTuitionInput, Student, SupplementInput, TuitionRecord
from tests.test_ieqas_recalc_db import make_school
from tests.test_ieqas_screens_db import api
from tests.test_ieqas_upload_db import STUDENT_HEADERS, analyze, book, student_row

pytestmark = pytest.mark.db

HEADERS = ["학번", "학기", "등록금 고지액", "납부일자", "납부방식", "환불여부"]


def tuition(no, method=None, *, paid="2025-08-25", refunded="N", term="2025년도 2학기"):
    return [no, term, 4_000_000, paid, method, refunded]


async def school(session):
    """Two 재학생 with form (6) uploaded: A1 without 납부방식, B1 in full."""
    tenant = await make_school(session)
    a = await analyze(session, tenant, "student-info", book(STUDENT_HEADERS, [student_row("A1"), student_row("B1")]))
    await up.commit(session, tenant, a, uploader="t", acknowledged=True)
    session.add_all(DomesticTuitionInput(tenant_id=tenant.id, semester=s, student_count=10, tuition_total=1,
                                         scholarship_total=0) for s in ("2025-2", "2026-1"))
    await upload(session, tenant, tuition("A1"), tuition("B1", "완납"))
    return tenant


async def upload(session, tenant, *rows):
    a = await analyze(session, tenant, "tuition", book(HEADERS, list(rows)))
    assert not a.blockers, a.blockers
    await up.commit(session, tenant, a, uploader="t", acknowledged=True)
    return a


async def value(session, tenant, field, no="A1"):
    return await session.scalar(select(getattr(TuitionRecord, field)).where(
        TuitionRecord.tenant_id == tenant.id, TuitionRecord.student_no == no))


def fill(field, val, no="A1"):
    return {"source": "6", "field": field, "value": val, "student_no": no, "semester": "2025-2"}


def test_unknown_payment_method_is_warned_listed_and_fillable(run_db) -> None:
    async def body(session):
        tenant = await school(session)
        a = await analyze(session, tenant, "tuition", book(HEADERS, [
            tuition("A1"), tuition("B1", None, refunded="Y")]))  # B1 is not counted, so it is not asked about
        assert a.replace["notices"][:2] == ["빈칸 1건이 기본값으로 처리됨",
                                            "납부방식 미입력 1건: 비어 있어 완납으로 보고 계산합니다"]
        assert not a.replace["needs_ack"]  # shown only: no checkbox

        assert await value(session, tenant, "payment_method") is None
        out = await supplement.missing(session, tenant)
        assert out["optional"] == [] and [(i["student_no"], i["field"], i["label"]) for i in out["items"]] == [
            ("A1", "payment_method", "납부방식")]  # holds the judgment back (revision 9)
        with pytest.raises(supplement.SupplementError):
            await supplement.apply(session, tenant, [fill("payment_method", "할부")])
        await supplement.apply(session, tenant, [fill("payment_method", "일부")])
        assert await value(session, tenant, "payment_method") == "일부"
        assert (await supplement.missing(session, tenant))["count"] == 0

    run_db(body)


def test_return_date_of_an_early_payment_can_be_filled(run_db) -> None:
    async def body(session):
        tenant = await school(session)
        await upload(session, tenant, tuition("A1", "완납", paid="2025-05-20"), tuition("B1", "완납"))
        assert [(i["student_no"], i["field"]) for i in (await supplement.missing(session, tenant))["optional"]] == [
            ("A1", "returned_on")]
        await supplement.apply(session, tenant, [fill("returned_on", "2025-09-01")])
        assert await value(session, tenant, "returned_on") == date(2025, 9, 1)
        assert (await supplement.missing(session, tenant))["optional"] == []

    run_db(body)


def test_reupload_says_how_many_typed_values_it_replaces(run_db) -> None:
    async def body(session):
        tenant = await school(session)

        async def warned(*rows):
            a = await analyze(session, tenant, "tuition", book(HEADERS, list(rows)))
            text = [w for w in a.replace["warnings"] if w.startswith("보완 입력값")]
            assert text == ([f"보완 입력값 {a.replace['supplements']}건이 지워집니다"]
                            if a.replace["supplements"] else [])
            assert a.replace["needs_ack"] or not text
            return a.replace["supplements"]

        same = (tuition("A1"), tuition("B1", "완납"))
        assert await warned(*same) == 0
        await supplement.apply(session, tenant, [fill("payment_method", "분할"), fill("payment_method", "일부", "B1")])
        await supplement.apply(session, tenant, [fill("payment_method", "일부")])  # typed again: one record
        assert len((await session.scalars(select(SupplementInput).where(
            SupplementInput.tenant_id == tenant.id))).all()) == 2
        assert await warned(*same) == 2
        assert await warned(tuition("A1", "일부"), tuition("B1", "완납")) == 1  # the file agrees with one of them
        assert await warned(tuition("B1", "일부")) == 1  # A1 is not in the file

        await upload(session, tenant, *same)
        assert await warned(*same) == 0  # already replaced
        # another form's typed values are not counted
        await supplement.apply(session, tenant, [{"source": "1", "field": "status_changed_on", "value": "2025-03-02",
                                                  "student_no": "A1"}])
        assert await warned(*same) == 0
        roster = book(STUDENT_HEADERS, [student_row("A1"), student_row("B1")])
        a = await analyze(session, tenant, "student-info", roster)
        assert a.replace["supplements"] == 1
        await up.commit(session, tenant, a, uploader="t", acknowledged=True)
        assert await session.scalar(select(Student.status_changed_on).where(
            Student.tenant_id == tenant.id, Student.student_no == "A1")) is None

    run_db(body)


def test_language_program_date_is_saved_checked_and_kept(run_db) -> None:
    async def body(session):
        tenant = await make_school(session, new_foreign_override_degree=None, new_foreign_override_grad=None)
        people = [student_row(f"A{i}") for i in range(10)]  # admitted 2025-2; the 10% 상한 is one student
        a = await analyze(session, tenant, "student-info", book(STUDENT_HEADERS, people))
        await up.commit(session, tenant, a, uploader="t", acknowledged=True)

        def claim(on, code=5):
            return {"claims": [{"student_no": "A0", "code": code, "completed_on": on}]}

        async with api(session, tenant) as client:
            async def row():
                screen = (await client.get("/ieqas/claims/lang_new")).json()
                assert screen["completion_code"] == 5
                return next(r for r in screen["rows"] if r["student_no"] == "A0")

            blank = await row()
            assert blank["completion_from"][:4] == "2023" and blank["completion_to"][:4] == "2025"
            url = "/ieqas/claims/lang_new"
            assert (await client.put(url, json=claim("2025-13-01"))).status_code == 422
            assert (await client.put(url, json=claim(None))).status_code == 200
            assert ((await row())["claim_status"], (await row())["completion_check"]) == ("counted", "unknown")
            preview = (await client.put(url + "?dry_run=true", json=claim("2020-01-01"))).json()
            assert next(r for r in preview["rows"] if r["student_no"] == "A0")["claim_status"] == "completion_out"
            assert (await client.put(url, json=claim("2025-01-31"))).status_code == 200
            assert ((await row())["completed_on"], (await row())["claim_status"]) == ("2025-01-31", "counted")

            async def form2(code):
                f = f"학번,구분,비고(소명자)\nA0,신입,{code}\n".encode("utf-8-sig")
                a = await up.analyze(session, tenant, up.official_form("topik"), f, "2.csv")
                await up.commit(session, tenant, a, uploader="t", acknowledged=True)
                return (await row())["completed_on"]

            assert await form2("⑤") == "2025-01-31" and await form2("⑥") is None
            await client.put(url, json=claim("2025-01-31", code=6))  # another code does not take a date
            assert (await row())["completed_on"] is None
            assert (await client.get("/ieqas/claims/lang_enrolled")).json()["completion_code"] is None

    run_db(body)
