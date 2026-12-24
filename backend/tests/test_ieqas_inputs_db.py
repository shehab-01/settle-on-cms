"""Screen inputs (api/services/ieqas_inputs.py, /ieqas inputs API) against a real Postgres.

Forms (10) and (11), 공시 import and 대조 (WO-09), 학과 → 계열, 학교명 별칭.
Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from api.services import ieqas_inputs as inputs
from ieqas.uploads.reader import UploadError
from models import AuditLog, DisclosureValue, LanguageScore, SchoolNameMap, Student
from tests.test_disclosure_parser import drop_grad, drop_univ, lang_grad, lang_univ, to_csv, to_xlsx
from tests.test_ieqas_recalc_db import make_school

pytestmark = pytest.mark.db


async def univ(session):
    tenant = await make_school(session)
    tenant.name = "한국대학교"
    await session.flush()
    return tenant


def test_import_sums_files_per_school(run_db) -> None:
    async def body(session):
        tenant = await univ(session)
        session.add(SchoolNameMap(alias="한국대학교 세종캠퍼스", canonical="한국대학교"))
        await session.flush()
        await inputs.import_disclosure(session, tenant, "4-1-대학.xlsx", to_xlsx(lang_univ()))
        record = await inputs.import_disclosure(session, tenant, "4-1-대학원.xlsx",
                                                to_xlsx(lang_grad("한국대학교 세종캠퍼스")))
        assert record.totals["enrolled"] == 40 and len(record.matched_rows) == 2
        await inputs.import_disclosure(session, tenant, "4-2-대학.xlsx", to_xlsx(drop_univ()))
        await inputs.import_disclosure(session, tenant, "4-2-대학원.xlsx", to_xlsx(drop_grad()))

        values = {v.indicator: v for v in (await session.scalars(
            select(DisclosureValue).where(DisclosureValue.tenant_id == tenant.id))).all()}
        lang, drop = values["lang_enrolled"], values["dropout"]
        assert (lang.base_year, lang.enrolled_degree, lang.enrolled_grad, lang.topik_degree, lang.topik_grad) == (
            2026, 120, 40, 40, 13)
        assert (drop.base_year, drop.enrolled, drop.dropped, drop.source) == (2025, 226, 15, "import")

        # Re-importing the 대학 file replaces its share instead of adding it twice.
        await inputs.import_disclosure(session, tenant, "4-2-대학-수정.xlsx", to_xlsx(drop_univ()), acknowledged=True)
        await session.refresh(drop)
        assert drop.enrolled == 226
        assert len(await inputs.list_imports(session, tenant)) == 5

    run_db(body)


def test_a_file_that_replaces_typed_values_or_repeats_needs_the_check(run_db) -> None:
    """WO-R9 with WO-U1, U2, U4: 검증 stores nothing and says what 확정 would replace."""
    async def body(session):
        tenant = await univ(session)
        file = ("4-2-대학.xlsx", to_xlsx(drop_univ()))
        first = await inputs.preview_disclosure(session, tenant, *file)
        assert first["file_kind"] == "4-2" and first["current"] is None and first["warnings"] == []
        assert await inputs.list_imports(session, tenant) == []

        await inputs.put_disclosure(session, tenant, "dropout", {"title_year": 2026, "base_year": 2025, "enrolled": 9,
                                                                 "dropped": 1})
        assert "직접 입력한 공시값" in (await inputs.preview_disclosure(session, tenant, *file))["warnings"][0]
        with pytest.raises(inputs.NeedsAcknowledgement):
            await inputs.import_disclosure(session, tenant, *file)
        await inputs.import_disclosure(session, tenant, *file, acknowledged=True, uploader="담당자")

        again = await inputs.preview_disclosure(session, tenant, *file)
        assert "이미 반영된 파일과 같습니다" in again["warnings"][0] and again["current"]["file_name"] == file[0]
        assert [(r["file_name"], r["in_use"]) for r in await inputs.list_imports(session, tenant)] == [(file[0], True)]
        # typed values on top: the file's numbers are no longer the 공시값
        await inputs.put_disclosure(session, tenant, "dropout", {"title_year": 2026, "base_year": 2025, "enrolled": 9,
                                                                 "dropped": 1})
        assert [r["in_use"] for r in await inputs.list_imports(session, tenant)] == [False]

    run_db(body)


def test_import_rejects_wrong_level_and_unknown_school(run_db) -> None:
    async def body(session):
        tenant = await univ(session)
        with pytest.raises(UploadError, match="이 학교 유형에 쓰지 않습니다"):
            await inputs.import_disclosure(session, tenant, "c.csv", to_csv(lang_univ(college=True)))
        with pytest.raises(UploadError, match="'없는대학교' 행이 없습니다"):
            await inputs.import_disclosure(session, tenant, "u.xlsx", to_xlsx(lang_univ()), school_name="없는대학교")

    run_db(body)


def test_compare_with_settleon_before_values(run_db) -> None:
    async def body(session):
        tenant = await univ(session)
        t = {"tenant_id": tenant.id}
        for i in range(3):
            session.add(Student(**t, student_no=f"S{i}", name=f"학생{i}", degree_program="UNDERGRAD",
                                admission_kind="FRESHMAN", admission_term="2024-1", admission_date=date(2024, 3, 1),
                                entry_track="KO_GENERAL", academic_status="ENROLLED"))
        await session.flush()
        for i in range(3):
            session.add(LanguageScore(**t, row_no=i + 1, student_no=f"S{i}", test_family="TOPIK", grade="4급",
                                      test_date=date(2025, 1, 1)))
        await session.flush()
        await inputs.import_disclosure(session, tenant, "4-1.xlsx", to_xlsx(lang_univ()))
        result = (await inputs.compare(session, tenant))["lang_enrolled"]
        assert result["status"] == "mismatch"
        items = {i["field"]: i for i in result["items"]}
        assert items["topik_degree"] == {"field": "topik_degree", "label": "TOPIK · 학위과정", "settleon": 3,
                                         "disclosure": 40, "diff": -37, "match": False}
        assert result["disclosure_ratio"] == "50"
        assert (await inputs.compare(session, tenant))["dropout"]["status"] == "missing"

        # an older base year stored as well: the 사유 still goes on the row 공시 대조 shows
        year = result["base_year"]
        session.add(DisclosureValue(tenant_id=tenant.id, indicator="lang_enrolled", title_year=year + 2,
                                    base_year=year + 1, enrolled_degree=1))
        await session.flush()
        await inputs.set_reason(session, tenant, "lang_enrolled", "4-바-1 기준일 차이")
        assert (await inputs.compare(session, tenant))["lang_enrolled"]["reason"] == "4-바-1 기준일 차이"

    run_db(body)


def test_school_names_are_scoped_to_the_school(run_db) -> None:
    async def body(session):
        tenant = await univ(session)
        session.add(SchoolNameMap(alias="다른대 본교", canonical="다른대학교"))
        await session.flush()
        await inputs.put_school_names(session, tenant, [{"alias": "한국대학교 세종캠퍼스"}, {"alias": "한국대학교"}])
        assert (await inputs.get_school_names(session, tenant))["aliases"] == [
            {"alias": "한국대학교 세종캠퍼스", "note": None}]  # its own name is not an alias
        with pytest.raises(inputs.InputError, match="다른 학교의 별칭"):
            await inputs.put_school_names(session, tenant, [{"alias": "다른대 본교"}])
        await inputs.put_school_names(session, tenant, [])
        aliases = sorted(await session.scalars(select(SchoolNameMap.alias)))
        assert aliases == ["다른대 본교"]  # the other school's alias stays

    run_db(body)


def test_api(run_db) -> None:
    import httpx

    from api.deps import get_current_tenant_id, require_active, require_tenant_admin
    from database import get_db
    from main import app

    async def body(session):
        tenant = await univ(session)
        session.add(Student(tenant_id=tenant.id, student_no="S1", name="학생", department="경영학과",
                            degree_program="UNDERGRAD", admission_kind="FRESHMAN", admission_term="2025-2",
                            entry_track="KO_GENERAL", academic_status="ENROLLED"))
        session.add(Student(tenant_id=tenant.id, student_no="S2", name="학생2", department="공학과",
                            field_group="공학", degree_program="UNDERGRAD", admission_kind="FRESHMAN",
                            admission_term="2025-2", entry_track="KO_GENERAL", academic_status="ENROLLED"))
        await session.flush()

        async def db():
            yield session

        user = SimpleNamespace(id=None, tenant_id=tenant.id, role="admin")
        app.dependency_overrides[get_db] = db
        app.dependency_overrides[get_current_tenant_id] = lambda: tenant.id
        app.dependency_overrides[require_active] = lambda: user
        app.dependency_overrides[require_tenant_admin] = lambda: user
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
                domestic = (await client.get("/ieqas/domestic")).json()
                assert [r["semester"] for r in domestic["rows"]] == ["2025-2", "2026-1"]
                saved = await client.put("/ieqas/domestic", json=[
                    {"semester": "2025년도 2학기", "student_count": 100, "tuition_total": 400_000_000,
                     "scholarship_total": 50_000_000}])
                assert saved.status_code == 200, saved.text
                assert saved.json()["rows"][0]["student_count"] == 100 and "ieqas" in saved.json()
                assert (await client.put("/ieqas/domestic", json=[
                    {"semester": "2024년도 1학기", "student_count": 1, "tuition_total": 1, "scholarship_total": 0}
                ])).status_code == 422
                assert (await client.put("/ieqas/domestic", json=[
                    {"semester": "2025-2", "student_count": -1, "tuition_total": 1, "scholarship_total": 0}
                ])).status_code == 422

                dept = (await client.get("/ieqas/dept-field-map")).json()
                assert dept == {"rows": [], "unmapped": ["경영학과"]}  # 공학과 already has its 계열 in form (1)
                dept = (await client.put("/ieqas/dept-field-map",
                                         json=[{"department": "경영학과", "field_group": "인문사회"}])).json()
                assert dept["rows"] == [{"department": "경영학과", "field_group": "인문사회"}] and dept["unmapped"] == []

                assert (await client.put("/ieqas/disclosures/tuition", json={})).status_code == 404
                assert (await client.put("/ieqas/disclosures/dropout", json={"enrolled": -3})).status_code == 422
                put = await client.put("/ieqas/disclosures/dropout",
                                       json={"base_year": 2025, "enrolled": 10, "dropped": 1})
                assert put.status_code == 200, put.text
                assert put.json()["dropout"]["enrolled"] == 10 and put.json()["dropout"]["source"] == "manual"
                compared = (await client.get("/ieqas/disclosures/compare")).json()
                assert compared["dropout"]["status"] == "mismatch"
                reason = await client.patch("/ieqas/disclosures/dropout/reason", json={"reason": "편입생 포함"})
                assert reason.json()["dropout"]["reason"] == "편입생 포함"
                assert (await client.patch("/ieqas/disclosures/lang_enrolled/reason",
                                           json={"reason": "x"})).status_code == 404

                preview = await client.post("/ieqas/disclosures/preview",
                                            files={"file": ("4-1.xlsx", to_xlsx(lang_univ()))})
                assert preview.status_code == 200 and preview.json()["warnings"] == [], preview.text
                imported = await client.post("/ieqas/disclosures/import",
                                             files={"file": ("4-1.xlsx", to_xlsx(lang_univ()))})
                assert imported.status_code == 201, imported.text
                assert imported.json()["import"]["totals"]["enrolled"] == 120
                repeat = await client.post("/ieqas/disclosures/import",
                                           files={"file": ("4-1.xlsx", to_xlsx(lang_univ()))})
                assert repeat.status_code == 409 and "이미 반영된 파일" in repeat.json()["detail"]
                history = (await client.get("/uploads/history")).json()
                assert [(h["type"], h["file"], h["status"]) for h in history] == [
                    ("대학알리미 공시값 (4-바-1 · 대학)", "4-1.xlsx", "현재 적용 중")]
                bad = await client.post("/ieqas/disclosures/import", files={"file": ("x.xlsx", b"not a workbook")})
                assert bad.status_code == 422

                names = await client.put("/ieqas/school-names", json=[{"alias": "한국대 세종"}])
                assert names.json()["aliases"] == [{"alias": "한국대 세종", "note": None}]
        finally:
            app.dependency_overrides.clear()

        actions = sorted(await session.scalars(select(AuditLog.action).where(AuditLog.tenant_id == tenant.id)))
        assert actions == ["IEQAS_DEPT_MAP_UPDATE", "IEQAS_DISCLOSURE_IMPORT", "IEQAS_DISCLOSURE_REASON",
                           "IEQAS_DISCLOSURE_UPDATE", "IEQAS_DOMESTIC_UPDATE", "IEQAS_SCHOOL_NAMES_UPDATE"]

    run_db(body)
