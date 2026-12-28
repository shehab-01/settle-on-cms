"""작업지시서 v2.4 개정 8 through the services and the API: what 검증 says about a file (H2, H8–H13), 보완 입력's saved
items (H4), and the answers to the eight questions.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy import select

from api.services import closing, ieqas_undo
from api.services import ieqas_supplement as supplement
from api.services import ieqas_upload as up
from models import AuditLog, ExemptionRecord, Student, SupplementInput, TuitionRecord
from tests.test_ceo_answers_db import HEADERS, fill, school, tuition, upload, value
from tests.test_ieqas_recalc_db import make_school
from tests.test_ieqas_upload_db import STUDENT_HEADERS, analyze, book, student_row
from tests.test_year_view_db import client_of

pytestmark = pytest.mark.db

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FULL = [*HEADERS, "장학금 수혜액", "장학금 구분", "장학금 지급확정", "결산서 반영"]
LAW = ["학번", "프로그램ID", "이수여부"]
LANGUAGE = ["학번", "자격증명", "급수", "취득점수"]


def files(content: bytes, name="f.xlsx") -> dict:
    return {"file": (name, content, XLSX)}


async def saved_of(session, tenant) -> list[tuple]:
    return [(s["student_no"], s["field"], s["value"]) for s in (await supplement.missing(session, tenant))["saved"]]


# ───────────── H2 ─────────────


def test_each_blank_cell_is_said_and_changes_nothing(run_db) -> None:
    async def body(session):
        tenant = await school(session)
        a = await analyze(session, tenant, "tuition", book(FULL, [
            [*tuition("A1", "완납", refunded=None), 1_000_000, "교내", None, None], [*tuition("B1", "완납"), 1_000_000, None, None, None]]))
        assert not a.blockers
        text = " / ".join(a.replace["notices"])
        for part in ("환불여부 미입력 1건: 비어 있어 환불 없음으로 봅니다", "장학금 구분 미입력 1건: 비어 있어 장학금을 집계에서 뺍니다",
                     "지급확정 미입력 1건: 비어 있어 장학금을 집계에서 뺍니다", "결산서 반영 미입력 1건: 비어 있어 장학금을 집계에서 뺍니다",
                     "빈칸 4건이 기본값으로 처리됨", "확정 불가"):
            assert part in text, text
        assert "납부방식" not in text and not a.replace["needs_ack"]
        await up.commit(session, tenant, a, uploader="t", acknowledged=True)
        row = await session.scalar(select(TuitionRecord).where(
            TuitionRecord.tenant_id == tenant.id, TuitionRecord.student_no == "B1"))
        assert (row.scholarship_type, row.scholarship_confirmed, row.scholarship_settled) == (None, None, None)
    run_db(body)


# ───────────── H4 ─────────────


def test_saved_items_are_shown_changed_and_put_back(run_db) -> None:
    async def body(session):
        tenant = await school(session)
        async with client_of(session, tenant) as client:
            r = await client.post("/ieqas/supplement", json={"items": [
                fill("payment_method", "분할"), {"source": "1", "field": "admission_kind", "value": "편입", "student_no": "B1"}]})
            assert r.status_code == 200, r.text
            saved = {s["student_no"]: s for s in r.json()["saved"]}
            assert (saved["A1"]["value"], saved["A1"]["label"], saved["A1"]["semester"]) == ("분할", "납부방식", "2025-2")
            assert saved["A1"]["name"] and saved["A1"]["saved_at"][:2] == "20"
            assert saved["B1"]["value"] == "편입"  # as the form writes it, not the stored code

            await client.post("/ieqas/supplement", json={"items": [fill("payment_method", "일부")]})
            assert ("A1", "payment_method", "일부") in await saved_of(session, tenant)

            r = await client.delete(f"/ieqas/supplement/{saved['A1']['id']}")
            assert r.status_code == 200 and [s["student_no"] for s in r.json()["saved"]] == ["B1"]
            assert [i["student_no"] for i in r.json()["items"]] == ["A1"]
            assert await value(session, tenant, "payment_method") is None
            assert (await client.delete(f"/ieqas/supplement/{saved['A1']['id']}")).status_code == 404

            await client.delete(f"/ieqas/supplement/{saved['B1']['id']}")  # it had a value: that one again
            assert await session.scalar(select(Student.admission_kind).where(
                Student.tenant_id == tenant.id, Student.student_no == "B1")) == "FRESHMAN"
        logs = [a.meta["summary"] for a in await session.scalars(select(AuditLog).where(
            AuditLog.tenant_id == tenant.id, AuditLog.action == "IEQAS_SUPPLEMENT"))]
        assert sum("되돌리기" in s for s in logs) == 2 and len(logs) == 5
    run_db(body)


def test_an_upload_takes_the_saved_items_and_its_undo_brings_them_back(run_db) -> None:
    async def body(session):
        tenant = await school(session)
        await supplement.apply(session, tenant, [fill("payment_method", "일부")])
        before = (await supplement.missing(session, tenant))["saved"]
        a = await analyze(session, tenant, "tuition", book(HEADERS, [tuition("A1"), tuition("B1", "완납")]))
        assert "보완 입력값 1건이 지워집니다" in a.replace["warnings"]
        out = await up.commit(session, tenant, a, uploader="t", acknowledged=True)
        after = await supplement.missing(session, tenant)
        assert after["saved"] == [] and [i["student_no"] for i in after["items"]] == ["A1"]  # "선택" again (T7)
        assert await session.scalar(select(SupplementInput.id).where(SupplementInput.tenant_id == tenant.id)) is None

        await ieqas_undo.undo(session, tenant, UUID(out["batch_id"]))
        assert (await supplement.missing(session, tenant))["saved"] == before
        assert await value(session, tenant, "payment_method") == "일부"
        [item] = before
        await supplement.revert(session, tenant, UUID(item["id"]))
        assert await value(session, tenant, "payment_method") is None
    run_db(body)


# ───────────── H8, H9 ─────────────


def test_a_corrected_connection_is_saved_at_once_and_used_for_the_same_headers(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await upload_students(session, tenant, "S1")
        headers = ["학번", "시험", "수준", "점수"]
        content = book(headers, [["S1", "TOPIK", "4급", 160]])
        async with client_of(session, tenant) as client:
            async def check():
                r = await client.post("/uploads/topik/validate", files=files(content))
                assert r.status_code == 200, r.text
                m = r.json()["mapping"]
                return m, {f["field"]: f for f in m["fields"]}

            async def save(mapping, code=200):
                r = await client.post("/uploads/topik/mapping", json={"fingerprint": found["fingerprint"], "mapping": mapping})
                assert r.status_code == code, r.text

            found, fields = await check()
            assert fields["grade"]["matched"] is None and fields["grade"]["suggest"] == 2
            await save({"student_no": 0, "test": 2, "grade": None, "score": 3})  # 급수 as the test: saved, and doubted
            found, fields = await check()
            assert found["profile_applied"] and fields["test"]["state"] == "doubt" and found["checks"] >= 1
            assert fields["grade"]["matched"] is None
            await save({"student_no": 0, "test": 1, "grade": 2, "score": 3})
            found, fields = await check()
            assert found["profile_applied"] and found["checks"] == 0
            assert [fields[k]["matched"] for k in ("test", "grade", "score")] == [1, 2, 3]
            await save({"nope": 0}, 422)
            await save({"test": -1}, 422)
    run_db(body)


async def upload_students(session, tenant, *nos) -> None:
    a = await analyze(session, tenant, "student-info", book(STUDENT_HEADERS, [student_row(n) for n in nos]))
    await up.commit(session, tenant, a, uploader="t", acknowledged=True)


def test_the_visa_form_has_the_same_help(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        async with client_of(session, tenant) as client:
            async def check(headers, row):
                r = await client.post("/uploads/visa/validate", files=files(book(headers, [row])))
                assert r.status_code == 200, r.text
                return r.json()

            out = await check(["학번", "비자", "만료일"], ["S1", "D-2", date(2027, 2, 28)])
            assert out["other_form"] is None and out["mapping"]["checks"] == 0
            [first] = out["first"]
            assert first["slug"] == "student-info" and first["message"] == "먼저 양식 (1) 학생 기본정보를 올려 주세요."
            assert "학생 명단(양식 1)에 없는 학번" in out["errors"][0]["message"]

            await upload_students(session, tenant, "S1")
            out = await check(["학번", "비자", "비자 끝나는 날"], ["S1", "D-2", date(2027, 2, 28)])
            assert out["first"] == [] and out["mapping"]["checks"] == 1
            r = await client.post("/uploads/visa/mapping", json={
                "fingerprint": out["mapping"]["fingerprint"],
                "mapping": {"student_no": 0, "visa_type": None, "expiry_date": 2, "issue_date": None}})
            assert r.status_code == 200, r.text
            out = await check(["학번", "비자", "비자 끝나는 날"], ["S1", "D-2", date(2027, 2, 28)])
            assert out["mapping"]["profile_applied"] and out["valid"] == 1

            out = await check(FULL, [*tuition("S1", "완납"), 0, None, None, None])
            assert out["other_form"]["slug"] == "tuition"
    run_db(body)


# ───────────── H10–H13 ─────────────


def test_a_file_of_another_form_is_recognised(run_db) -> None:
    async def body(session):
        tenant = await school(session)
        content = book(FULL, [[*tuition("A1", "완납"), 0, None, None, None]])
        other = (await analyze(session, tenant, "illegal-stay", content)).other_form
        assert other["name"].startswith("(6) ") and other["slug"] == "tuition" and other["matched"] > other["chosen_matched"]
        assert (await analyze(session, tenant, "tuition", content)).other_form is None
        by_hand = await analyze(session, tenant, "illegal-stay", content, mapping={"student_no": 0, "confirmed_on": 3})
        assert by_hand.other_form is None
    run_db(body)


def test_forms_that_need_another_one_first(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        a = await analyze(session, tenant, "tuition", book(HEADERS, [tuition("A1"), tuition("A2")]))
        [first] = a.first
        assert first["slug"] == "student-info" and first["blocks"]
        assert first["detail"] == "학번이 (1)에 없어 (6)을 확정할 수 없습니다. 2행 모두 같은 사유입니다."
        assert "오류 2행이 있어 확정할 수 없습니다" in a.blockers

        await upload_students(session, tenant, "A1", "A2")
        assert (await analyze(session, tenant, "tuition", book(HEADERS, [tuition("A1")]))).first == []
        a = await analyze(session, tenant, "law-education", book(LAW, [["A1", "P1", "Y"], ["A2", "P1", "Y"]]))
        [first] = a.first
        assert first["slug"] == "law-session" and first["message"] == "먼저 양식 (9) 한국법령교육 운영현황을 올려 주세요."
        assert first["detail"] == "프로그램ID가 (9)에 없어 (7)을 확정할 수 없습니다. 2행 모두 같은 사유입니다."
        assert a.rows[0].parsed.errors == ["먼저 양식 (9) 한국법령교육 운영현황을 올려 주세요 (프로그램ID: P1)"]
        assert {f["code"]: f["after"] for f in up.describe_forms(2026)}["7"] == ["1", "9"]
    run_db(body)


def test_error_rows_far_down_are_returned(run_db) -> None:
    async def body(session):
        tenant = await school(session)
        n = up.MAX_ROWS_RETURNED + 20
        rows = [student_row(f"N{i:04}") for i in range(n)]
        rows[-1][STUDENT_HEADERS.index("과정구분")] = "모름"
        out = up.analysis_body(await analyze(session, tenant, "student-info", book(STUDENT_HEADERS, rows)))
        assert out["error"] == 1 and len(out["rows"]) == up.MAX_ROWS_RETURNED + 1 and out["rows"][-1]["result"] == "오류"
    run_db(body)


# ───────────── the answers ─────────────


def test_a_missing_completion_date_is_a_warning_of_the_check(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await upload_students(session, tenant, *(f"S{i}" for i in range(20)))
        session.add(ExemptionRecord(tenant_id=tenant.id, indicator="lang_new", student_no="S0", code=5, evidence_ref="E1",
                                    status="claimed"))
        await session.flush()

        async def item():
            found = await closing.check(session, tenant.id, 2026)
            return next(i for i in found["items"] if i["key"] == "completion_date")

        got = await item()
        assert (got["level"], got["label"], got["count"], got["unit"]) == ("warning", "수료일 없음", 1, "건")
        row = await session.scalar(select(ExemptionRecord).where(ExemptionRecord.tenant_id == tenant.id))
        row.completed_on = date(2025, 12, 1)
        await session.flush()
        assert (await item())["count"] == 0
    run_db(body)


def test_only_an_admin_deletes_a_draft(run_db) -> None:
    async def body(session):
        from api.deps import get_current_user
        from main import app

        tenant = await make_school(session)
        async with client_of(session, tenant) as client:
            r = await client.post("/tenant/years", json={"year": 2027, "track": "new", "tuition_basis_option": "option1",
                                                         "law_basis_option": "option1"})
            assert r.status_code == 200, r.text
            staff = SimpleNamespace(id=None, tenant_id=tenant.id, status="active", role="office", name="담당", password_hash="x")
            admin = app.dependency_overrides[get_current_user]
            app.dependency_overrides[get_current_user] = lambda: staff
            assert (await client.delete("/tenant/years/2027")).status_code == 403
            app.dependency_overrides[get_current_user] = admin
            assert (await client.delete("/tenant/years/2027")).status_code == 200
    run_db(body)
