"""IEQAS v2.3 acceptance tests TC-13 ~ TC-16 against Postgres (CMS adapter, screen inputs, uploads and the API).

These follow the final work order §9 definitions (WO v2.3 개정 2). Where §9 asks for a boundary triple (바로 아래 ·
같은 값 · 바로 위) it is run here too (TC-14: 공시값 = SettleOn 값 −1 / ±0 / +1). TC-01 ~ TC-12 and the pure side of
TC-15 are in test_tc_wo.py.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import contextlib
import json
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from api.services import ieqas_inputs as inputs
from api.services import ieqas_recalc
from api.services import ieqas_review as review
from api.services import ieqas_supplement as supplement
from api.services import ieqas_upload as up
from ieqas.calc.language import LanguageScoreIn
from ieqas.calc.tuition import DomesticIn, TuitionRecordIn
from ieqas.pipeline import TenantData
from ieqas.uploads.reader import UploadError
from models import (
    AuditLog,
    DeptFieldMap,
    DisclosureImport,
    DisclosureValue,
    DomesticTuitionInput,
    ExemptionRecord,
    IndicatorResult,
    LanguageScore,
    RuleConfig,
    Student,
    VerdictResult,
)
from models.operations import UploadBatch
from tests import ieqas_sample as sample
from tests.builders import roster, student
from tests.test_disclosure_parser import drop_grad, lang_grad, to_xlsx
from tests.test_ieqas_recalc_db import make_school, write
from tests.test_ieqas_upload_db import add_students, book

pytestmark = pytest.mark.db

LANG_COLUMNS = ("enrolled", "topik", "english_track", "english_country")


@contextlib.asynccontextmanager
async def api(session, tenant):
    """An API client signed in to ``tenant`` (the school the session's tenant id names)."""
    import httpx

    from api.deps import get_current_tenant_id, require_active, require_tenant_admin
    from database import get_db
    from main import app

    async def db():
        yield session

    user = SimpleNamespace(id=None, tenant_id=tenant.id, role="admin")
    app.dependency_overrides[get_db] = db
    app.dependency_overrides[get_current_tenant_id] = lambda: tenant.id
    app.dependency_overrides[require_active] = lambda: user
    app.dependency_overrides[require_tenant_admin] = lambda: user
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            yield client
    finally:
        app.dependency_overrides.clear()


async def count(session, model, *where) -> int:
    return await session.scalar(select(func.count()).select_from(model).where(*where))


async def snapshot(session, tenant) -> dict:
    """The school's stored v2.3 results: every stage row and the verdict."""
    rows = (await session.scalars(select(IndicatorResult).where(
        IndicatorResult.tenant_id == tenant.id, IndicatorResult.stage.is_not(None)))).all()
    out = {(r.indicator_code, r.applicant_type, r.stage): (r.calculated_value, r.numerator, r.denominator,
                                                            r.judgment, r.status, (r.detail or {}).get("cells"))
           for r in rows}
    verdict = await session.scalar(select(VerdictResult).where(VerdictResult.tenant_id == tenant.id))
    out["verdict"] = None if verdict is None else (verdict.verdict, verdict.detail.get("counts"))
    return out


# ───────────── TC-13 대상 ─────────────
# 대학원대학: 학위과정 컬럼으로 입력 → 계산에 포함, 일반 대학원 컬럼은 입력 불가.


def retitled(table: list[list]) -> list[list]:
    """A 대학알리미 대학원 file as the 대학원대학 file of the same layout (the title names the level)."""
    table = [list(row) for row in table]
    table[0][0] = table[0][0].replace("(대학원)", "(대학원대학)")
    return table


async def grad_school(session, **kw):
    tenant = await make_school(session, school_type="GRAD_SCHOOL", **kw)
    tenant.name = "한국대학교"  # the school in the 공시 test files
    await session.flush()
    return tenant


def grad_univ_data() -> TenantData:
    """30 석사·박사 students 재학 throughout; 10 meet by TOPIK, 2 영어트랙 by an English test (40.00).

    The same counts as the 한국대학교 row of ``lang_grad`` (유학생 30, TOPIK 10, 영어트랙 2, 영어권 0).
    """
    english = {"G28", "G29"}
    students = roster(*(student(f"G{i:02d}", program_level="박사" if i % 3 == 0 else "석사",
                                entry_track="영어트랙" if f"G{i:02d}" in english else "한국어 비예체능")
                        for i in range(30)))
    scores = [LanguageScoreIn(i + 1, f"G{i:02d}", "TOPIK", None, "5급", date(2025, 12, 1)) for i in range(10)]
    scores += [LanguageScoreIn(11, "G28", "TOEFL_PBT", Decimal(550), None, date(2025, 12, 1)),
               LanguageScoreIn(12, "G29", "IELTS", Decimal("6.5"), None, date(2025, 12, 1))]
    tuition = [TuitionRecordIn(1, "G01", "2025-2", 4_000_000, date(2025, 8, 25), refunded=False)]  # a 석사 row
    domestic = [DomesticIn("2025-2", 1, 4_000_000, 0), DomesticIn("2026-1", 1, 4_000_000, 0)]
    return TenantData(students=students, scores=scores, tuition=tuition, domestic=domestic)


async def grad_school_with_disclosures(session):
    tenant = await grad_school(session)
    await write(session, tenant, grad_univ_data())
    await inputs.import_disclosure(session, tenant, "4-1-대학원대학.xlsx", to_xlsx(retitled(lang_grad("다른대학교"))))
    await inputs.import_disclosure(session, tenant, "4-2-대학원대학.xlsx", to_xlsx(retitled(drop_grad())))
    return tenant


def test_tc13_degree_columns_of_a_graduate_university_enter_the_calculation(run_db) -> None:
    async def body(session):
        tenant = await grad_school_with_disclosures(session)

        # The 대학원대학 file fills the 학위과정 columns only.
        lang = await session.scalar(select(DisclosureValue).where(
            DisclosureValue.tenant_id == tenant.id, DisclosureValue.indicator == "lang_enrolled"))
        assert [getattr(lang, f"{f}_degree") for f in LANG_COLUMNS] == [30, 10, 2, 0]
        assert [getattr(lang, f"{f}_grad") for f in LANG_COLUMNS] == [None] * 4
        imports = (await session.scalars(select(DisclosureImport.school_level).where(
            DisclosureImport.tenant_id == tenant.id))).all()
        assert sorted(imports) == ["grad_univ", "grad_univ"]

        calc = await ieqas_recalc.recalculate(session, tenant)
        enrolled = calc.outcomes["lang_enrolled"].before
        assert enrolled.cells == {"n1": 10, "n2": 0, "n3": 2, "n4": 0, "n5": 0, "n6": 0, "d1": 30, "d2": 0}
        assert enrolled.ratio == Decimal("40.00") and enrolled.judgment == "met"
        dropout = calc.outcomes["dropout"].before  # 4-바-2 대학원대학 학위과정: 재적 20+5+1, 탈락 2+0+1
        assert dropout.cells == {"dropped": 3, "enrolled": 26}
        assert dropout.ratio == Decimal("11.54")
        assert calc.outcomes["tuition"].before.cells["b"] == 1  # 석사 is the 대학원대학 tuition population

        compared = (await inputs.compare(session, tenant))["lang_enrolled"]
        items = {i["field"]: i for i in compared["items"]}
        assert all(items[f"{f}_degree"]["match"] for f in LANG_COLUMNS)
        assert compared["settleon_ratio"] == compared["disclosure_ratio"] == "40"

    run_db(body)


def test_tc13_general_graduate_files_are_refused_for_a_graduate_university(run_db) -> None:
    async def body(session):
        tenant = await grad_school(session)
        refused = "대학원 파일은 이 학교 유형에 쓰지 않습니다 (대학원대학 파일을 올려 주세요)"
        for name, table in (("4-1-대학원.xlsx", lang_grad()), ("4-2-대학원.xlsx", drop_grad())):
            with pytest.raises(UploadError, match=refused.replace("(", r"\(").replace(")", r"\)")):
                await inputs.import_disclosure(session, tenant, name, to_xlsx(table))
        async with api(session, tenant) as client:
            r = await client.post("/ieqas/disclosures/import", files={"file": ("4-1-대학원.xlsx", to_xlsx(lang_grad()))})
            assert r.status_code == 422 and refused in r.json()["detail"]
        for model in (DisclosureImport, DisclosureValue):
            assert await count(session, model, model.tenant_id == tenant.id) == 0

        # The calculation has no 일반 대학원 column for a 대학원대학: every 석사·박사 student is 학위과정.
        await write(session, tenant, grad_univ_data())
        calc = await ieqas_recalc.compute(session, tenant)
        for stage in (calc.outcomes["lang_enrolled"].before, calc.outcomes["lang_enrolled"].after):
            assert (stage.cells["d1"], stage.cells["d2"], stage.cells["n2"]) == (30, 0, 0)

    run_db(body)


def test_tc13_general_graduate_values_cannot_be_typed_in_for_a_graduate_university(run_db) -> None:
    async def body(session):
        tenant = await grad_school(session)
        async with api(session, tenant) as client:
            r = await client.put("/ieqas/disclosures/lang_enrolled",
                                 json={"enrolled_degree": 30, "topik_degree": 10, "enrolled_grad": 5, "topik_grad": 2})
        stored = await session.scalar(select(DisclosureValue).where(DisclosureValue.tenant_id == tenant.id))
        assert stored is None or (stored.enrolled_grad, stored.topik_grad) == (None, None)
        assert r.status_code == 422

    run_db(body)


def test_tc13_compare_does_not_hold_the_general_graduate_column_against_a_graduate_university(run_db) -> None:
    async def body(session):
        tenant = await grad_school_with_disclosures(session)
        compared = (await inputs.compare(session, tenant))["lang_enrolled"]
        assert compared["status"] == "match"

    run_db(body)


def test_tc13_new_student_count_for_the_general_graduate_column_is_not_used(run_db) -> None:
    async def body(session):
        tenant = await grad_school(session, new_foreign_override_grad=5)
        fresh = roster(*(student(f"F{i}", program_level="석사", admission_term="2026-1", admission_date=date(2026, 3, 1))
                         for i in range(4)))
        await write(session, tenant, TenantData(students=fresh, scores=[
            LanguageScoreIn(1, "F0", "TOPIK", None, "5급", date(2025, 12, 1))]))
        new = (await ieqas_recalc.compute(session, tenant)).outcomes["lang_new"]
        assert (new.before.cells["d1"], new.before.cells["d2"]) == (4, 0)

    run_db(body)


# ───────────── TC-14 대상 ─────────────
# 공시 대조: 공시와 다른 값 입력 → 경고 표시, 소명 사유 입력 후 진행. 공시값 = SettleOn 값 −1 / ±0 / +1.
# School: 6 학부 students 재학 throughout (3 with TOPIK 4급+) and one who left (자퇴) in the window, so the roster
# recount is 재적 7 · 탈락 1 (2025.4.1) and 재학 소명 전 is TOPIK 3 of 6.


def tc14_data() -> TenantData:
    students = roster(*(student(f"S{i}") for i in range(6)),
                      student("W1", enrollment_status="자퇴", status_changed_on=date(2025, 9, 1)))
    scores = [LanguageScoreIn(i + 1, f"S{i}", "TOPIK", None, "4급", date(2025, 12, 1)) for i in range(3)]
    return TenantData(students=students, scores=scores)


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_tc14_value_different_from_the_disclosure_is_flagged_and_a_reason_lets_it_proceed(run_db, delta: int) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, tc14_data())
        mismatch = delta != 0
        lang_value = {"base_year": 2026, "enrolled_degree": 6, "topik_degree": 3 + delta,
                      **{f"{f}_{c}": 0 for f in LANG_COLUMNS for c in ("degree", "grad")
                         if (f, c) not in (("enrolled", "degree"), ("topik", "degree"))}}
        async with api(session, tenant) as client:
            for indicator, value in (("dropout", {"base_year": 2025, "enrolled": 7, "dropped": 1 + delta}),
                                     ("lang_enrolled", lang_value)):
                put = await client.put(f"/ieqas/disclosures/{indicator}", json=value)
                assert put.status_code == 200, put.text
                assert put.json()["ieqas"]["ok"] is True

            compared = (await client.get("/ieqas/disclosures/compare")).json()
            drop, lang = compared["dropout"], compared["lang_enrolled"]
            assert drop["status"] == lang["status"] == ("mismatch" if mismatch else "match")
            assert {i["field"]: i["diff"] for i in drop["items"]} == {"enrolled": 0, "dropped": -delta}
            assert next(i for i in lang["items"] if i["field"] == "topik_degree")["diff"] == -delta
            assert drop["reason"] is None and lang["reason"] is None

            # 경고 표시 on the indicator itself: the 소명 전 value comes from the 공시, the roster says otherwise.
            indicators = {i["indicator"]: i for i in (await client.get("/ieqas/indicators")).json()}
            warning = f"명단 재계산(재적 7명·탈락 1명)이 공시값(재적 7명·탈락 {1 + delta}명)과 다릅니다"
            assert (warning in indicators["dropout"]["before"]["warnings"]) is mismatch
            assert indicators["dropout"]["before"]["numerator"] == str(1 + delta)

            if mismatch:  # 소명 사유 입력
                for indicator in ("dropout", "lang_enrolled"):
                    r = await client.patch(f"/ieqas/disclosures/{indicator}/reason",
                                           json={"reason": "  25.4.1 이후 편입생 반영  "})
                    assert r.status_code == 200
                    assert r.json()[indicator]["reason"] == "25.4.1 이후 편입생 반영"
                    assert r.json()[indicator]["status"] == "mismatch"  # the difference stays visible
                compared = (await client.get("/ieqas/disclosures/compare")).json()
                assert compared["dropout"]["reason"] == compared["lang_enrolled"]["reason"] == "25.4.1 이후 편입생 반영"

            # 진행: the calculation and the verdict go on with the 공시 value as 소명 전.
            again = await client.post("/ieqas/recalculate")
            assert again.status_code == 200 and again.json()["verdict"]
            detail = (await client.get("/ieqas/indicators/dropout")).json()
            assert detail["before"]["cells"] == {"dropped": 1 + delta, "enrolled": 7}

        actions = list(await session.scalars(select(AuditLog.action).where(
            AuditLog.tenant_id == tenant.id, AuditLog.action == "IEQAS_DISCLOSURE_REASON")))
        assert len(actions) == (2 if mismatch else 0)

    run_db(body)


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_tc14_upload_totals_different_from_the_roster_need_a_reason_to_confirm(run_db, delta: int) -> None:
    # Upload stage 집계 대조 (WO §8): the school's own 집계셀 against the recount of the rows it uploaded.
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1", "S2")
        content = book(["학번", "학기", "등록금 고지액", "납부일자", "환불여부"], [
            ["S1", "2025년도 2학기", 4_000_000, "2025-08-25", "N"],
            ["S2", "2025년도 2학기", 4_000_000, "2025-08-25", "N"]])
        form = up.official_form("tuition")
        entered = {"b": 2 + delta, "c": 8000, "d": 0}
        a = await up.analyze(session, tenant, form, content, "upload.xlsx", aggregate=entered)
        items = {i["key"]: i for i in a.aggregate["items"]}
        assert (items["b"]["computed"], items["b"]["diff"]) == (2, delta)
        assert a.aggregate["differences"] == (1 if delta else 0)
        if delta:
            assert any("집계 차이 1건: 사유를 입력해야 확정할 수 있습니다" in b for b in a.blockers)
            with pytest.raises(up.ConfirmBlocked):
                await up.commit(session, tenant, a, uploader="담당자")
            a = await up.analyze(session, tenant, form, content, "upload.xlsx", aggregate=entered,
                                 aggregate_reason="공시 기준 인원으로 집계")
        assert a.blockers == []
        await up.commit(session, tenant, a, uploader="담당자")
        batch = await session.scalar(select(UploadBatch).where(UploadBatch.tenant_id == tenant.id))
        assert batch.meta["aggregate"]["reason"] == ("공시 기준 인원으로 집계" if delta else None)

    run_db(body)


# ───────────── TC-15 대상 ─────────────
# 어학연수 키: course_type = language_program → 아직 사용 불가, 데이터에 영향 없음.

LANGUAGE_PROGRAM = "language_program"


def test_tc15_language_program_rows_leave_degree_results_unchanged(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, sample.sample_data())
        await ieqas_recalc.recalculate(session, tenant)
        before = await snapshot(session, tenant)
        rules = await ieqas_recalc.load_ruleset(session, tenant)
        data_before = await ieqas_recalc.load_data(session, tenant, rules)

        t = {"tenant_id": tenant.id, "course_type": LANGUAGE_PROGRAM}
        session.add(Student(**t, student_no="LP1", name="연수생", degree_program="UNDERGRAD", admission_kind="FRESHMAN",
                            admission_term="2026-1", admission_date=date(2026, 3, 1), entry_track="KO_GENERAL",
                            academic_status="ENROLLED"))
        await session.flush()
        session.add_all([
            LanguageScore(**t, row_no=1, student_no="LP1", test_family="TOPIK", grade="6급",
                          test_date=date(2025, 12, 1)),
            DomesticTuitionInput(**t, semester="2025-2", student_count=1, tuition_total=1, scholarship_total=0),
            ExemptionRecord(**t, indicator="lang_new", student_no="LP1", code=6),
            DisclosureValue(**t, indicator="dropout", title_year=2026, base_year=2025, enrolled=1, dropped=1),
            DeptFieldMap(**t, department="한국어과정", field_group="어학연수"),
        ])
        await session.flush()

        assert await ieqas_recalc.load_data(session, tenant, rules) == data_before
        await ieqas_recalc.recalculate(session, tenant)
        assert await snapshot(session, tenant) == before
        assert before["verdict"][0] == "pass"

    run_db(body)


def test_tc15_language_program_cannot_be_used_yet(run_db) -> None:
    async def body(session):
        assert set(await session.scalars(select(RuleConfig.course_type).distinct())) == {"degree"}

        # No screen switches a school to it: the settings API has no such field.
        tenant = await make_school(session)
        async with api(session, tenant) as client:
            r = await client.put("/tenant/config", json={"course_type": LANGUAGE_PROGRAM})
            assert r.status_code == 200, r.text
        await session.refresh(tenant)
        assert tenant.course_type == "degree"

        # A school stored with the key anyway gets no rules, so nothing is calculated or stored for it.
        lp = await make_school(session, course_type=LANGUAGE_PROGRAM)
        assert (await ieqas_recalc.load_ruleset(session, lp)).rules == []
        result = await ieqas_recalc.recalculate_quietly(session, lp.id)
        assert result["ok"] is False and "no rule" in result["error"]
        for model in (IndicatorResult, VerdictResult):
            assert await count(session, model, model.tenant_id == lp.id) == 0

    run_db(body)


# ───────────── TC-16 대상 ─────────────
# 다중 테넌트: 다른 tenant_id로 조회 → 데이터 미노출.

B_PATHS = ("/ieqas/verdict", "/ieqas/indicators", "/ieqas/indicators/tuition", "/ieqas/indicators/law_edu",
           "/ieqas/indicators/lang_new", "/ieqas/indicators/lang_enrolled", "/ieqas/indicators/dropout",
           "/ieqas/missing", "/ieqas/disclosures", "/ieqas/disclosures/compare", "/ieqas/disclosures/imports",
           "/ieqas/domestic", "/ieqas/dept-field-map")


async def school_a(session):
    tenant = await make_school(session)
    await write(session, tenant, sample.sample_data())
    session.add_all([
        DeptFieldMap(tenant_id=tenant.id, department="경영학과", field_group="인문사회"),
        DisclosureValue(tenant_id=tenant.id, indicator="lang_enrolled", title_year=2026, base_year=2026,
                        enrolled_degree=10, topik_degree=10, mismatch_reason="A대학 불일치 사유"),
    ])
    await session.flush()
    await ieqas_recalc.recalculate(session, tenant)
    await review.put(session, tenant, "tuition", "before", "97.22", "A대학 검토 메모")
    return tenant


def test_tc16_other_school_sees_none_of_the_data_through_the_services(run_db) -> None:
    async def body(session):
        a = await school_a(session)
        b = await make_school(session)

        rules = await ieqas_recalc.load_ruleset(session, b)
        assert await ieqas_recalc.load_data(session, b, rules) == TenantData()
        assert await review.load(session, b) == {}
        assert await inputs.get_disclosures(session, b) == {"lang_enrolled": None, "dropout": None}
        assert {k: v["status"] for k, v in (await inputs.compare(session, b)).items()} == {
            "lang_enrolled": "missing", "dropout": "missing"}
        assert await inputs.list_imports(session, b) == []
        assert await inputs.get_dept_map(session, b) == {"rows": [], "unmapped": []}
        assert all(r["student_count"] is None for r in (await inputs.get_domestic(session, b))["rows"])
        assert (await supplement.missing(session, b))["count"] == 0
        assert await snapshot(session, b) == {"verdict": None}  # nothing stored for B by A's calculation

        # A still has all of it.
        assert len((await ieqas_recalc.load_data(session, a, rules)).students) == sample.N
        assert set(await review.load(session, a)) == {("tuition", "before")}

    run_db(body)


def test_tc16_other_school_sees_none_of_the_data_through_the_api(run_db) -> None:
    async def body(session):
        a = await school_a(session)
        a_results = await snapshot(session, a)
        b = await make_school(session)

        async with api(session, b) as client:
            bodies = {}
            for path in B_PATHS:
                r = await client.get(path)
                assert r.status_code == 200, (path, r.text)
                bodies[path] = r.json()
            # B writes its own inputs; A's must not move.
            domestic = [{"semester": "2025-2", "student_count": 1, "tuition_total": 1, "scholarship_total": 0}]
            assert (await client.put("/ieqas/domestic", json=domestic)).status_code == 200
            assert (await client.put("/ieqas/indicators/tuition/review",
                                     json={"stage": "before", "value": "1.00"})).status_code == 200

        dump = json.dumps(bodies, ensure_ascii=False)
        for no in sample.sample_data().students:
            assert f'"{no}"' not in dump, no
        for secret in ("A대학 불일치 사유", "A대학 검토 메모", "경영학과", "97.22"):
            assert secret not in dump, secret
        tuition = next(i for i in bodies["/ieqas/indicators"] if i["indicator"] == "tuition")
        assert tuition["before"]["status"] == "missing_input" and tuition["before"]["review"] is None
        assert bodies["/ieqas/indicators/tuition"]["rows"] == []
        assert bodies["/ieqas/indicators/law_edu"]["population"] == []
        assert bodies["/ieqas/indicators/lang_new"]["rows"] == []
        assert bodies["/ieqas/missing"]["count"] == 0
        assert bodies["/ieqas/disclosures"] == {"lang_enrolled": None, "dropout": None}
        assert bodies["/ieqas/disclosures/imports"] == []
        assert bodies["/ieqas/dept-field-map"] == {"rows": [], "unmapped": []}

        # A's data, results and review are untouched by B, and A still sees them.
        assert await snapshot(session, a) == a_results
        async with api(session, a) as client:
            mine = {i["indicator"]: i for i in (await client.get("/ieqas/indicators")).json()}
            assert mine["tuition"]["before"]["ratio"] == "97.22"
            assert mine["tuition"]["before"]["review"]["value"] == "97.22"
            domestic = (await client.get("/ieqas/domestic")).json()["rows"]
            assert [r["student_count"] for r in domestic] == [1000, 1000]

    run_db(body)
