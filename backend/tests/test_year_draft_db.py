"""새 평가연도 초안 (WO-Y6–Y10; api/services/draft.py): it starts with the 재학생 only, is worked on without touching the
current year, says 초안 on its files, becomes the current year only after its 점검, and can be deleted.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import gzip
import io
import json
from datetime import date
from decimal import Decimal
from urllib.parse import unquote

import pytest
from openpyxl import load_workbook
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import undefer

from api.services import draft, years
from ieqas.rules.loader import load_seed_rules, rule_from_row
from models import (
    AuditLog,
    DisclosureValue,
    IndicatorResult,
    RuleConfig,
    Student,
    Tenant,
    TenantBackup,
    TenantYear,
    TuitionRecord,
    VisaRecord,
)
from tests.test_eval_year_db import rows_of
from tests.test_ieqas_upload_db import STUDENT_HEADERS, book, student_row
from tests.test_upload_undo_db import FEE, fee
from tests.test_year_closing_db import closable, counts
from tests.test_year_view_db import client_of, full_school, stored, upload

pytestmark = pytest.mark.db
NEXT = {"X-Eval-Year": "2027"}
START = {"year": 2027, "track": "survey", "tuition_basis_option": "option2", "law_basis_option": "option1"}


async def states(client) -> dict:
    return {y["year"]: y["state"] for y in (await client.get("/tenant/years")).json()["years"]}


def test_a_new_year_starts_as_a_draft_with_the_students_on_the_register_only(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        nos = list(await session.scalars(select(Student.student_no).where(
            Student.tenant_id == tenant.id, Student.academic_status == "ENROLLED").order_by(Student.student_no).limit(5)))
        gone = dict(zip(nos, ("LEAVE", "GRADUATED", "COMPLETED", "WITHDRAWN", "EXPELLED"), strict=True))
        for no, status in gone.items():
            await session.execute(update(Student).where(Student.tenant_id == tenant.id, Student.student_no == no)
                                  .values(academic_status=status))
        before = await stored(session, tenant)
        now = {s.student_no: s for s in await session.scalars(select(Student).where(Student.tenant_id == tenant.id))}
        enrolled = {n for n, s in now.items() if s.academic_status in ("ENROLLED", "LEAVE")}
        assert enrolled & set(nos) == {nos[0]} and len(enrolled) > 1  # 휴학 comes too (개정 8, answer 4)
        async with client_of(session, tenant) as client:
            assert (await client.get("/tenant/years")).json()["next"] == {"year": 2027, "students": len(enrolled)}
            for bad, code in (({**START, "year": 2028}, 409), ({**START, "track": "x"}, 422),
                              ({**START, "law_basis_option": "x"}, 422)):
                assert (await client.post("/tenant/years", json=bad)).status_code == code
            r = await client.post("/tenant/years", json=START)
            assert r.status_code == 200 and r.json()["next"] is None and r.json()["current"] == 2026, r.text
            assert (await states(client))[2027] == "draft"
            for year in (2027, 2028):
                again = await client.post("/tenant/years", json={**START, "year": year})
                assert again.status_code == 409 and "초안은 1개만" in again.json()["detail"]

            made = (await client.get("/tenant/config", headers=NEXT)).json()
            assert (made["eval_year"], made["track"], made["tuition_basis_option"], made["certification_status"]) == (
                2027, "survey", "option2", "NOT_CERTIFIED")
            assert made["total_foreign_count"] is None and made["student_count"] == len(enrolled)
            verdict = (await client.get("/ieqas/verdict", headers=NEXT)).json()
            assert (verdict["eval_year"], verdict["track"]) == (2027, "survey")
        await years.leave(session, tenant.id)
        assert await stored(session, tenant) == before
        data = await rows_of(session, tenant, 2027)
        assert [name for name, rows in data.items() if rows] == ["students"]
        same = ("academic_status", "name", "nationality", "admission_term", "admission_kind", "department", "entry_track", "field_group")
        for s in await session.scalars(select(Student).where(Student.tenant_id == tenant.id, Student.eval_year == 2027)
                                       .execution_options(all_years=True)):
            assert [getattr(s, f) for f in same] == [getattr(now[s.student_no], f) for f in same]
    run_db(body)


def test_working_on_the_draft_leaves_the_current_year_alone(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        before = await stored(session, tenant)
        async with client_of(session, tenant) as client:
            history = (await client.get("/indicators/history/years")).json()
            trends = (await client.get("/indicators/trends")).json()
            await client.post("/tenant/years", json={**START, "track": "monitoring"})
            r = await upload(client, "student-info", STUDENT_HEADERS, [student_row("202700001")], NEXT)
            assert r.status_code == 200, r.text
            r = await upload(client, "tuition", FEE, [fee("202700001", term="2026년도 2학기")], NEXT)
            assert r.status_code == 200, r.text
            assert (await client.put("/tenant/config", headers=NEXT, json={"total_foreign_count": 9})).status_code == 200

            # results of a 초안 are for its own screens only
            assert (await client.get("/indicators/history/years")).json() == history
            assert (await client.get("/indicators/trends")).json() == trends
            own = (await client.get("/indicators/history/years", headers=NEXT)).json()
            assert (own[0]["year"], own[0]["badge_label"]) == ("2027", "초안")

            # the file names and the title say 초안
            for headers, said in ((NEXT, True), (None, False)):
                r = await client.get("/uploads/student-info/template", headers=headers)
                title = load_workbook(io.BytesIO(r.content)).active["A1"].value
                assert ("초안" in title, "초안" in unquote(r.headers["content-disposition"])) == (said, said)
            draft_form = (await client.get("/uploads/student-info/template", headers=NEXT)).content
            for headers, warned in ((NEXT, False), (None, True)):
                r = await client.post("/uploads/student-info/validate", headers=headers,
                                      files={"file": ("f.xlsx", draft_form)})
                assert any("평가연도 2027 양식입니다" in w for w in r.json()["replace"]["warnings"]) is warned

            compared = (await client.get("/ieqas/disclosures/compare", headers=NEXT)).json()
            assert {c["status"] for c in compared.values()} == {"missing"}
            # past results are entered up to the current year only, also while the 초안 is open
            rows = book(["지표", "평가연도", "산출값"], [["중도탈락률", 2026, 1], ["중도탈락률", 2024, 2]])
            r = (await client.post("/indicators/history/import", headers=NEXT, files={"file": ("h.xlsx", rows)})).json()
            assert r["imported"] == 1 and "현재 평가연도 2026" in r["errors"][0]["message"]
            await session.execute(delete(IndicatorResult).where(
                IndicatorResult.tenant_id == tenant.id, IndicatorResult.eval_year == 2024))

            # the current year is not changed by typing the year, nor is the 초안 closed
            r = await client.put("/tenant/config", json={"eval_year": 2027})
            assert r.status_code == 409 and "진행 중으로 올리기" in r.json()["detail"]
            r = await client.post("/tenant/years/2027/close", json={})
            assert r.status_code == 409 and "초안입니다" in r.json()["detail"]
        await years.leave(session, tenant.id)
        assert await stored(session, tenant) == before
    run_db(body)


def test_the_draft_becomes_the_current_year_after_its_check(run_db) -> None:
    async def body(session):
        tenant, seen = await closable(session)
        async with client_of(session, tenant) as client:
            await client.post("/tenant/years", json={**START, "track": "monitoring"})
            await client.put("/tenant/config", headers=NEXT, json={"total_foreign_count": 9})
            found = (await client.get("/tenant/years/2027/check")).json()
            left = counts(found)
            assert found["draft"] and not found["ready"]
            assert (left["previous_open"], left["disclosure_missing"]) == (1, 2)
            assert "previous_open" not in counts((await client.get("/tenant/years/2026/check")).json())

            async def promote(year=2027, acknowledged=("undetermined",)):
                return await client.post(f"/tenant/years/{year}/promote", json={"acknowledged": list(acknowledged)})

            r = await promote(acknowledged=left)
            assert r.status_code == 409 and "공시값 없음 2건" in r.json()["detail"]
            assert (await promote(2026)).status_code == 409 and (await promote(2025)).status_code == 409

            # 공시자료 that differ need a 사유
            await years.choose(session, tenant.id, 2027)
            compared = (await client.get("/ieqas/disclosures/compare", headers=NEXT)).json()
            for key, numbers in (("lang_enrolled", {"enrolled_degree": 99}), ("dropout", {"enrolled": 99, "dropped": 0})):
                await years.choose(session, tenant.id, 2027)
                session.add(DisclosureValue(tenant_id=tenant.id, indicator=key, base_year=compared[key]["base_year"],
                                            title_year=2027, source="manual", **numbers))
            await session.flush()
            left = counts((await client.get("/tenant/years/2027/check")).json())
            assert left["disclosure_reason"] == 2 and "disclosure_missing" not in left
            for key in ("lang_enrolled", "dropout"):
                r = await client.patch(f"/ieqas/disclosures/{key}/reason", headers=NEXT, json={"reason": "기준 시점 차이"})
                assert r.status_code == 200, r.text
            r = await promote()
            assert r.status_code == 409 and "2026 평가연도 마감 안 함" in r.json()["detail"]
            assert (await client.post("/tenant/years/2026/close", json={"acknowledged": seen})).status_code == 200
            closed = await stored(session, tenant)
            from api.deps import get_current_user
            from main import app
            user = app.dependency_overrides[get_current_user]()
            user.role = "office"
            assert (await promote()).status_code == 403
            user.role = "admin"
            r = await promote(acknowledged=())
            assert r.status_code == 409 and "확정 불가 지표" in r.json()["detail"]

            r = await promote()
            assert r.status_code == 200, r.text
            assert r.json()["current"] == 2027 and r.json()["next"]["year"] == 2028
            assert {y["year"]: (y["state"], y["closed"]) for y in r.json()["years"]} == {
                2027: ("current", False), 2026: ("input", True), 2025: ("not_started", False)}
            config = (await client.get("/tenant/config")).json()
            assert (config["eval_year"], config["total_foreign_count"], config["tuition_basis_option"]) == (
                2027, 9, "option2")
            assert (await client.get("/ieqas/disclosures/compare")).json()["dropout"]["reason"] == "기준 시점 차이"
            title = load_workbook(io.BytesIO((await client.get("/uploads/student-info/template")).content)).active["A1"]
            assert "평가연도 2027" in title.value and "초안" not in title.value
            assert (await promote()).status_code == 409 and (await client.delete("/tenant/years/2027")).status_code == 409
        after = await stored(session, tenant)
        assert {k: after[k] for k in ("data", "indicator_results", "verdict_results")} == {
            k: closed[k] for k in ("data", "indicator_results", "verdict_results")}
        logs = [a.action for a in await session.scalars(select(AuditLog).where(
            AuditLog.tenant_id == tenant.id, AuditLog.target_type == "eval_year"))]
        assert sorted(logs) == ["EVAL_YEAR_CLOSE", "EVAL_YEAR_PROMOTE"]
    run_db(body)


def test_only_a_draft_can_be_deleted_and_a_backup_is_kept(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        session.add(VisaRecord(tenant_id=tenant.id, student_no="V1", visa_type="D-2", expiry_date=date(2027, 2, 28)))
        await session.flush()
        before = await stored(session, tenant)
        async with client_of(session, tenant) as client:
            await client.post("/tenant/years", json={"year": 2025, "track": "new"})
            await client.post("/tenant/years", json=START)
            await client.get("/ieqas/verdict", headers=NEXT)
            for year in (2025, 2026, 2028):
                assert (await client.delete(f"/tenant/years/{year}")).status_code == 409
            r = await client.delete("/tenant/years/2027")
            assert r.status_code == 200 and r.json()["next"]["year"] == 2027, r.text
            assert (await client.get("/tenant/config", headers=NEXT)).status_code == 409
            assert set(await states(client)) == {2025, 2026}
            [b] = (await client.get("/admin/reset/preview")).json()["backups"]
            assert b["reason"] == "draft" and b["table_counts"]["students"] > 0 and "visa_records" not in b["table_counts"]
            assert (await client.post("/tenant/years", json=START)).status_code == 200  # and it can be started again
        await years.leave(session, tenant.id)
        assert await stored(session, tenant) == before
        copy = await session.scalar(select(TenantBackup).options(undefer(TenantBackup.content)).where(
            TenantBackup.tenant_id == tenant.id))
        doc = json.loads(gzip.decompress(copy.content))
        assert doc["eval_year"] == 2027 and {s["eval_year"] for s in doc["tables"]["students"]} == {2027}
        assert await session.scalar(select(VisaRecord.student_no).where(VisaRecord.tenant_id == tenant.id)) == "V1"
    run_db(body)


def test_the_rules_start_as_a_copy_of_the_year_before(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        own = dict(tenant_id=tenant.id, rule_key="own", indicator="TUITION", track="monitoring", school_type="*",
                   course_type="degree", comparator="gte", value=Decimal("99"), unit="%", outcome="pass")
        session.add(RuleConfig(**own, year=2026))
        await session.execute(delete(RuleConfig).where(RuleConfig.year == 2027, RuleConfig.tenant_id.is_(None)))
        await session.flush()
        async with client_of(session, tenant) as client:
            assert (await client.post("/tenant/years", json=START)).status_code == 200
            assert (await client.get("/ieqas/verdict", headers=NEXT)).status_code == 200
        rows = [rule_from_row(r) for r in await session.scalars(select(RuleConfig).where(RuleConfig.year == 2027))]
        mine = [r for r in rows if r.tenant_id == tenant.id]
        assert [r.value for r in mine] == [Decimal("99")] and "2026 기준 복사" in mine[0].status

        def plain(rules):
            return sorted((r.rule_key, str(r.value), str(r.value_text), str(r.lower_bound)) for r in rules)

        def exact(rules):
            return plain([rule_from_row(r) for r in rules])

        await session.execute(delete(RuleConfig).where(RuleConfig.year == 2027, RuleConfig.tenant_id.is_(None)))
        from seeds.rule_configs import seed
        await seed(session, 2027)
        seeded = await session.scalars(select(RuleConfig).where(RuleConfig.year == 2027, RuleConfig.tenant_id.is_(None)))
        assert plain(r for r in rows if r.tenant_id is None) == exact(seeded)
        assert len(rows) - 1 == len(load_seed_rules(2027))
        await draft.delete(session, tenant.id, 2027)
        assert await session.scalar(select(func.count()).select_from(RuleConfig).where(
            RuleConfig.tenant_id == tenant.id)) == 1  # its 2026 one
    run_db(body)


def test_the_new_year_is_only_asked_about(run_db, monkeypatch) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            async def asked(headers=None):
                return [n["text"] for n in (await client.get("/notifications", headers=headers)).json()
                        if n["id"] == "new-year"]

            monkeypatch.setattr(years, "today", lambda: date(2026, 12, 31))
            assert await asked() == []
            monkeypatch.setattr(years, "today", lambda: date(2027, 1, 1))
            assert await asked() == ["2027 연도를 시작할까요?"]
            assert await session.scalar(select(func.count()).select_from(TenantYear).where(
                TenantYear.tenant_id == tenant.id)) == 0
            await client.post("/tenant/years", json=START)
            assert await asked() == [] and await asked(NEXT) == []
    run_db(body)


def test_the_year_is_not_skipped_by_typing_it(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            r = await client.put("/tenant/config", json={"eval_year": 2027})
            assert r.status_code == 409 and "새 연도 시작" in r.json()["detail"]
            for year in (2025, 2026):  # an earlier year, and back to one the school has
                assert (await client.put("/tenant/config", json={"eval_year": year})).status_code == 200
            await session.execute(delete(TuitionRecord).where(TuitionRecord.tenant_id == tenant.id))
            await session.execute(delete(Student).where(Student.tenant_id == tenant.id))
            assert (await client.put("/tenant/config", json={"eval_year": 2027})).status_code == 200  # nothing to lose
    run_db(body)
