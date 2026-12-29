"""연도 마감 (WO-R2, U7, Y3, Y4; api/services/closing.py): what a year needs before it is closed, that nothing changes a
closed one, and that closing it again keeps the earlier copy.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import gzip
import json
import re
from decimal import Decimal

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import undefer

from api.deps import WRITES, get_current_tenant_id, of_a_year, require_tenant_admin
from api.services import closing, ieqas_recalc, years
from ieqas.rules.loader import load_seed_rules, rule_from_values, rule_values, seed_years
from models import (
    AuditLog,
    ClaimEvidenceFile,
    DeptFieldMap,
    DisclosureValue,
    ExemptionRecord,
    LawEducationCompletion,
    RuleConfig,
    Tenant,
    TuitionRecord,
    VisaRecord,
    YearClosing,
    YearClosingFile,
)
from tests.test_ieqas_upload_db import STUDENT_HEADERS, student_row
from tests.test_year_view_db import PAST, client_of, full_school, stored, upload

pytestmark = pytest.mark.db

# Writes a closed year does not stop: they are kept by student or by school, or check the year themselves.
FREE = {
    "PATCH /evidence/{item_id}", "POST /history/actions", "POST /history/requests",
    "POST /home/events", "PATCH /home/events/{event_id}", "DELETE /home/events/{event_id}",
    "POST /operations/complaints", "POST /operations/counsel",
    "POST /users", "POST /users/{user_id}/invite", "DELETE /users/{user_id}", "PATCH /users/{user_id}/role",
    "PATCH /users/{user_id}/status",
    "POST /visa/changes", "PATCH /visa/changes/{change_id}", "DELETE /visa/changes/{change_id}",
    "PATCH /visa/student/{student_no}", "PUT /students/{sno}/visa", "DELETE /students/{sno}/visa",
    "POST /ieqas/form-check", "POST /ieqas/template-check", "POST /ieqas/reports",
    "PUT /ieqas/submission/{track}/checks", "POST /indicators/history/import", "PUT /tenant/config",
    "POST /tenant/years", "POST /tenant/years/{year}/close", "POST /tenant/years/{year}/reopen",
    "POST /tenant/years/{year}/promote", "DELETE /tenant/years/{year}",
}


def counts(found: dict) -> dict[str, int]:
    return {i["key"]: i["count"] for i in found["items"] if i["count"]}


async def settle(session, tenant) -> None:
    """Give every 소명 a 사유 and a 증빙, and the 공시 불일치 a 사유."""
    await session.execute(update(TuitionRecord).where(TuitionRecord.tenant_id == tenant.id, TuitionRecord.is_claim)
                          .values(claim_reason=1))
    claims = {("tuition", no) for no in await session.scalars(select(TuitionRecord.student_no).where(
        TuitionRecord.tenant_id == tenant.id, TuitionRecord.is_claim))}
    claims |= {(c.indicator, c.student_no) for c in await session.scalars(select(ExemptionRecord).where(
        ExemptionRecord.tenant_id == tenant.id))}
    calc = await ieqas_recalc.compute(session, tenant)
    claims |= {("law_edu", a.student_no) for a in calc.outcomes["law_edu"].attendance if a.is_claim}
    for indicator, no in claims:
        session.add(ClaimEvidenceFile(tenant_id=tenant.id, indicator=indicator, student_no=no, file_name="z.pdf",
                                      content_type="application/pdf", size_bytes=4, sha256="z" * 64, content=b"%PDF"))
    await session.execute(update(LawEducationCompletion).where(
        LawEducationCompletion.tenant_id == tenant.id, LawEducationCompletion.is_claim).values(claim_reason=1))
    await session.execute(update(DisclosureValue).where(DisclosureValue.tenant_id == tenant.id)
                          .values(mismatch_reason="명단 정리 시점 차이"))
    await session.flush()
    session.expire_all()
    await session.refresh(tenant)


async def closable(session) -> tuple[Tenant, list[str]]:
    tenant = await full_school(session)
    await settle(session, tenant)
    found = await closing.check(session, tenant.id, 2026)
    assert found["ready"], found
    return tenant, [i["key"] for i in found["items"] if i["count"]]


def test_rules_survive_the_copy() -> None:
    for year in seed_years():
        for rule in load_seed_rules(year):
            assert rule_from_values(json.loads(json.dumps(rule_values(rule)))) == rule


def test_the_check_blocks_until_everything_is_settled(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            found = (await client.get("/tenant/years/2026/check")).json()
            left = counts(found)
            assert not found["ready"] and {"claim_reason", "claim_evidence", "disclosure_reason"} <= left.keys()
            evidence = next(i for i in found["items"] if i["key"] == "claim_evidence")
            assert "/dashboard/claims?indicator=dropout" in {p["href"] for p in evidence["parts"]}
            r = await client.post("/tenant/years/2026/close", json={"acknowledged": list(left)})
            assert r.status_code == 409 and "소명 사유 미입력 1건" in r.json()["detail"]

            await settle(session, tenant)
            found = (await client.get("/tenant/years/2026/check")).json()
            assert found["ready"] and set(counts(found)) == {"disclosure_missing"}  # 4-바-1 was not uploaded
            r = await client.post("/tenant/years/2026/close", json={})
            assert r.status_code == 409 and "확인 체크가 필요합니다: 공시값 없음 1건" in r.json()["detail"]
            assert await session.scalar(select(func.count()).select_from(YearClosing)) == 0

            r = await client.post("/tenant/years/2026/close", json={"acknowledged": ["disclosure_missing"]})
            assert r.status_code == 200, r.text
            assert r.json()["years"][0] == {"year": 2026, "state": "current", "track": "monitoring", "closed": True}
            assert (await client.post("/tenant/years/2026/close", json={})).status_code == 409
            [c] = (await client.get("/tenant/years/closings")).json()
            assert (c["round"], c["reopened_at"], c["warnings"][0]["key"]) == (1, None, "disclosure_missing")
            assert (await client.get("/tenant/years/2025/check")).status_code == 409  # not started

            # an empty year has nothing to keep
            await client.post("/tenant/years", json={"year": 2025, "track": "new"})
            assert counts((await client.get("/tenant/years/2025/check")).json())["roster"] == 1
            assert (await client.post("/tenant/years/2025/close", json={})).status_code == 409
    run_db(body)


def _writes():
    """(method, path) of every route of a school that changes something."""
    from main import app

    def calls(d):
        yield d.call
        for x in d.dependencies:
            yield from calls(x)

    for r in app.routes:
        if hasattr(r, "dependant") and {get_current_tenant_id, require_tenant_admin} & set(calls(r.dependant)):
            for method in r.methods & WRITES:
                yield method, r.path


def test_every_write_is_refused_in_a_closed_year(run_db) -> None:
    async def body(session):
        tenant, seen = await closable(session)
        await closing.close(session, tenant.id, 2026, set(seen))
        before = await stored(session, tenant)
        routes = list(_writes())
        assert {f"{m} {p}" for m, p in routes if not of_a_year(p, {})} == FREE
        async with client_of(session, tenant) as client:
            for method, path in routes:
                if of_a_year(path, {}):
                    url = re.sub(r"{\w+}", "tuition", path)
                    r = await client.request(method, url)
                    assert r.status_code == 409 and "마감되어 읽기 전용" in r.json()["detail"], (method, path, r.text)
            assert [h["can_undo"] for h in (await client.get("/uploads/history")).json()].count(True) == 0
            for path in ("/ieqas/verdict", "/ieqas/claims/tuition", "/ieqas/disclosures/compare", "/ieqas/indicators",
                         "/ieqas/missing", "/students/list", "/home/summary", "/uploads/student-info/template"):
                assert (await client.get(path)).status_code == 200, path
            # another year is not affected
            await client.post("/tenant/years", json={"year": 2025, "track": "monitoring"})
            r = await upload(client, "student-info", STUDENT_HEADERS, [student_row("202500001")], PAST)
            assert r.status_code == 200, r.text
        assert await stored(session, tenant) == before
        await years.leave(session, tenant.id)
        with pytest.raises(years.YearError):  # nor from a script
            await ieqas_recalc.recalculate(session, tenant)
    run_db(body)


def test_settings_of_a_closed_year(run_db) -> None:
    async def body(session):
        tenant, seen = await closable(session)
        async with client_of(session, tenant) as client:
            await client.post("/tenant/years/2026/close", json={"acknowledged": seen})
            form = (await client.get("/tenant/config")).json()
            for change in ({"track": "survey"}, {"name": "다른대학교"}, {"total_foreign_count": None}):
                r = await client.put("/tenant/config", json={**form, **change})
                assert r.status_code == 409 and "읽기 전용" in r.json()["detail"], change
            assert (await client.put("/tenant/config", json=form)).status_code == 200  # nothing changed
            # the school goes on in another year, and comes back to the closed one without changing it
            r = await client.put("/tenant/config", json={**form, "eval_year": 2025, "track": "new"})
            assert (r.status_code, r.json()["config"]["track"]) == (200, "new")
            again = {**(await client.get("/tenant/config")).json(), "eval_year": 2026}
            assert (await client.put("/tenant/config", json={**again, "track": "survey"})).status_code == 409
            assert (await client.put("/tenant/config", json=again)).json()["config"]["track"] == "monitoring"
    run_db(body)


def test_later_rules_and_school_changes_do_not_reach_a_closed_year(run_db) -> None:
    async def body(session):
        tenant, seen = await closable(session)
        session.add(DeptFieldMap(tenant_id=tenant.id, department="경영학과", field_group="인문사회"))
        await session.flush()
        await closing.close(session, tenant.id, 2026, set(seen))
        async with client_of(session, tenant) as client:
            async def shown(headers=None):
                out = {p: (await client.get(p, headers=headers)).json() for p in (
                    "/ieqas/verdict", "/ieqas/indicators/tuition", "/ieqas/indicators/lang_new",
                    "/ieqas/indicators/dropout", "/ieqas/claims/law_edu", "/ieqas/dept-field-map")}
                return out, (await client.get("/tenant/config", headers=headers)).json()

            was, config = await shown()
            session.add(RuleConfig(tenant_id=tenant.id, rule_key="own", indicator="TUITION", track="monitoring",
                                   school_type="*", course_type="degree", year=2026, comparator="gte",
                                   value=Decimal("99"), unit="%", outcome="pass"))
            await session.execute(update(DeptFieldMap).values(field_group="다른 계열"))
            await session.flush()
            assert (await shown())[0] == was

            await client.put("/tenant/config", json={"eval_year": 2025})  # the school goes on in another year
            await client.put("/tenant/config", json={"name": "새이름대학교", "school_type": "COLLEGE", "sido": "부산광역시"})
            closed, closed_config = await shown({"X-Eval-Year": "2026"})
            assert closed == was
            assert {k: closed_config[k] for k in config} == config

            await client.post("/tenant/years/2026/reopen", json={"reason": "정정"})
            opened, now = await shown({"X-Eval-Year": "2026"})
            assert (now["name"], now["school_type"]) == ("새이름대학교", "COLLEGE")
            assert opened["/ieqas/dept-field-map"] != was["/ieqas/dept-field-map"]
            assert opened["/ieqas/indicators/tuition"] != was["/ieqas/indicators/tuition"]
    run_db(body)


def test_reopening_needs_a_reason_and_keeps_the_first_copy(run_db) -> None:
    async def body(session):
        tenant, seen = await closable(session)
        async with client_of(session, tenant) as client:
            await client.post("/tenant/years/2026/close", json={"acknowledged": seen})
            for bad in ({}, {"reason": ""}):
                assert (await client.post("/tenant/years/2026/reopen", json=bad)).status_code == 422
            assert (await client.post("/tenant/years/2026/reopen", json={"reason": "  "})).status_code == 409
            r = await client.post("/tenant/years/2026/reopen", json={"reason": "등록금 파일 정정"})
            assert r.status_code == 200 and r.json()["years"][0]["closed"] is False
            assert (await client.post("/tenant/years/2026/reopen", json={"reason": "x"})).status_code == 409

            r = await client.put("/tenant/config", json={"total_foreign_count": 150})
            assert r.status_code == 200 and r.json()["ieqas"]["ok"]
            await session.execute(ClaimEvidenceFile.__table__.delete().where(
                ClaimEvidenceFile.tenant_id == tenant.id, ClaimEvidenceFile.sha256 != "z" * 64))
            r = await client.post("/tenant/years/2026/close", json={"acknowledged": seen})
            assert r.status_code == 200, r.text

            second, first = (await client.get("/tenant/years/closings")).json()
            assert (second["round"], first["round"], first["reopen_reason"]) == (2, 1, "등록금 파일 정정")
            copies = {c["round"]: json.loads(gzip.decompress(
                (await client.get(f"/tenant/years/closings/{c['id']}/copy")).content)) for c in (first, second)}
        assert [copies[n]["frozen"]["settings"]["total_foreign_count"] for n in (1, 2)] == [120, 150]
        one, two = copies[1]["tables"], copies[2]["tables"]
        assert len(one["students"]) == len(two["students"]) > 0 and "upload_undos" not in one
        assert len(one["claim_evidence_files"]) == len(two["claim_evidence_files"]) + 2  # the two of rich_data
        assert "content" not in one["claim_evidence_files"][0]
        files = {f.sha256: f.content for f in await session.scalars(
            select(YearClosingFile).options(undefer(YearClosingFile.content)).where(YearClosingFile.tenant_id == tenant.id))}
        assert files.keys() == {f["sha256"] for f in one["claim_evidence_files"]} and files["z" * 64] == b"%PDF"
        logs = [a.action for a in await session.scalars(select(AuditLog).where(
            AuditLog.tenant_id == tenant.id, AuditLog.target_type == "eval_year").order_by(AuditLog.created_at))]
        assert sorted(logs) == sorted(["EVAL_YEAR_CLOSE", "EVAL_YEAR_REOPEN", "EVAL_YEAR_CLOSE",
                                       "EVAL_YEAR_COPY_DOWNLOAD", "EVAL_YEAR_COPY_DOWNLOAD"])
    run_db(body)


def test_only_an_admin_closes_and_the_visa_file_still_works(run_db) -> None:
    async def body(session):
        tenant, seen = await closable(session)
        no = await session.scalar(select(TuitionRecord.student_no).where(TuitionRecord.tenant_id == tenant.id))
        async with client_of(session, tenant) as client:
            from api.deps import get_current_user
            from main import app
            user = app.dependency_overrides[get_current_user]()
            user.role = "office"
            for action, sent in (("close", {"acknowledged": seen}), ("reopen", {"reason": "x"})):
                assert (await client.post(f"/tenant/years/2026/{action}", json=sent)).status_code == 403
            user.role = "admin"
            await client.post("/tenant/years/2026/close", json={"acknowledged": seen})
            before = await stored(session, tenant)
            r = await upload(client, "visa", ["학번", "비자유형", "체류만료일"], [[no, "D-2", "2027-02-28"]])
            assert r.status_code == 200 and r.json()["ieqas"]["ok"], r.text
            assert await session.scalar(select(VisaRecord.visa_type).where(VisaRecord.tenant_id == tenant.id)) == "D-2"
            after = await stored(session, tenant)
            assert [k for k in before["data"] if before["data"][k] != after["data"][k]] == [
                "upload_batches", "upload_undos"]  # its own history and undo
            assert before["verdict_results"] == after["verdict_results"]
    run_db(body)
