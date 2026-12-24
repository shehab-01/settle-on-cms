"""The 평가연도 selector (WO-Y1, Y3, Y5; api/services/years.py ``choose``): a request that names another year reads and
writes only that year, and the school's current year stays as it is.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import io
from contextlib import asynccontextmanager
from datetime import date
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from api.services import ieqas_recalc
from database import Base
from ieqas.uploads.forms import FORMS, for_year
from models import AuditLog, Tenant, TenantYear, VisaRecord
from tests.test_eval_year_db import rows_of
from tests.test_ieqas_recalc_db import make_school, rich_data, write
from tests.test_ieqas_upload_db import STUDENT_HEADERS, book, student_row
from tests.test_upload_undo_db import FEE, fee

pytestmark = pytest.mark.db
PAST = {"X-Eval-Year": "2025"}


@asynccontextmanager
async def client_of(session, tenant):
    """The app with a signed-in admin of the school; the 평가연도 header is handled for real."""
    import httpx

    from api.deps import get_current_user
    from database import get_db
    from main import app

    async def db():
        yield session

    user = SimpleNamespace(id=None, tenant_id=tenant.id, status="active", role="admin", name="담당", password_hash="x")
    app.dependency_overrides[get_db] = db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            yield client
    finally:
        app.dependency_overrides.clear()


async def full_school(session) -> Tenant:
    tenant = await make_school(session)
    await write(session, tenant, rich_data())
    tenant.total_foreign_count = 120
    await session.flush()
    await ieqas_recalc.recalculate(session, tenant)
    return tenant


async def stored(session, tenant) -> dict:
    """The school's row and its 2026 data and results, as the database has them."""
    t, out = Tenant.__table__, {"data": await rows_of(session, tenant, 2026)}
    out["tenant"] = {k: v for k, v in (await session.execute(select(t).where(t.c.id == tenant.id))).mappings().one().items()
                     if k != "updated_at"}
    for name in ("indicator_results", "verdict_results"):
        r = Base.metadata.tables[name]
        skip = {"id", "calculated_at", "computed_at", "created_at", "updated_at"}
        rows = (await session.execute(select(r).where(r.c.tenant_id == tenant.id, r.c.eval_year == 2026))).mappings()
        out[name] = sorted((str({k: v for k, v in row.items() if k not in skip}) for row in rows))
    return out


async def upload(client, slug, header, rows, headers=None, ack="true"):
    return await client.post(f"/uploads/{slug}/commit", headers=headers, data={"acknowledged": ack},
                             files={"file": ("f.xlsx", book(header, rows))})


def test_a_past_year_is_started_with_its_own_track_and_no_numbers(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            years = (await client.get("/tenant/years")).json()
            assert years["current"] == 2026
            assert [(y["year"], y["state"]) for y in years["years"]] == [(2026, "current"), (2025, "not_started")]

            early = await client.get("/tenant/config", headers=PAST)
            assert early.status_code == 409 and "아직 시작하지 않았습니다" in early.json()["detail"]

            assert (await client.post("/tenant/years", json={"year": 2025, "track": "new"})).status_code == 200
            assert (await client.post("/tenant/years", json={"year": 2025, "track": "new"})).status_code == 409
            for year in (2028, 2024):  # 2027 is the next year (초안, test_year_draft_db.py); 2024 has no 판정 기준
                assert (await client.post("/tenant/years", json={"year": year, "track": "new"})).status_code == 409

            past = (await client.get("/tenant/config", headers=PAST)).json()
            assert (past["eval_year"], past["track"], past["certification_status"]) == (2025, "new", "NOT_CERTIFIED")
            assert past["total_foreign_count"] is None and past["student_count"] == 0
            now = (await client.get("/tenant/config")).json()
            assert (now["eval_year"], now["track"], now["total_foreign_count"]) == (2026, "monitoring", 120)
            assert (await client.get("/tenant/config", headers={"X-Eval-Year": "x"})).status_code == 422
    run_db(body)


def test_entering_a_past_year_leaves_the_current_year_alone(run_db) -> None:
    """The design's done criterion: 2025 자료를 올려도 2026 자료와 값이 바뀌지 않음."""
    async def body(session):
        tenant = await full_school(session)
        before = await stored(session, tenant)
        async with client_of(session, tenant) as client:
            await client.post("/tenant/years", json={"year": 2025, "track": "monitoring"})
            students = [student_row(f"2025{i:05}") for i in range(6)]
            r = await upload(client, "student-info", STUDENT_HEADERS, students, PAST)
            assert r.status_code == 200, r.text
            r = await upload(client, "tuition", FEE, [fee("202500000", term="2024년도 2학기")], PAST)
            assert r.status_code == 200, r.text
            saved = await client.put("/tenant/config", headers=PAST, json={"total_foreign_count": 77, "track": "survey"})
            assert saved.status_code == 200 and saved.json()["ieqas"]["ok"] is True

            assert (await client.get("/tenant/config", headers=PAST)).json()["total_foreign_count"] == 77
            verdict = (await client.get("/ieqas/verdict", headers=PAST)).json()
            assert (verdict["eval_year"], verdict["track"]) == (2025, "survey")
            history = (await client.get("/uploads/history", headers=PAST)).json()
            assert len(history) == 2 and history[0]["can_undo"]
            assert (await client.get("/uploads/history")).json() == []

            undo = (await client.get("/uploads/undo", headers=PAST)).json()
            done = await client.post("/uploads/undo", headers=PAST, json={"batch_id": undo["batch_id"]})
            assert done.status_code == 200, done.text
            verdict = (await client.get("/ieqas/verdict")).json()
            assert (verdict["eval_year"], verdict["track"]) == (2026, "monitoring")

        assert await stored(session, tenant) == before
        past = await rows_of(session, tenant, 2025)
        assert len(past["students"]) == 6 and not past["tuition_records"]
        row = await session.scalar(select(TenantYear).where(TenantYear.tenant_id == tenant.id))
        assert (row.settings["total_foreign_count"], row.settings["track"]) == (77, "survey")
        logs = {a.action: a.meta for a in await session.scalars(select(AuditLog).where(AuditLog.tenant_id == tenant.id))}
        assert logs["TENANT_CONFIG_UPDATE"]["eval_year"] == 2025
        assert logs["TENANT_CONFIG_UPDATE"]["summary"].startswith("[2025] ")
        assert "eval_year" not in logs["EVAL_YEAR_START"]
    run_db(body)


def test_what_belongs_to_the_school_cannot_change_from_a_past_year(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        session.add(VisaRecord(tenant_id=tenant.id, student_no="V1", visa_type="D-2", expiry_date=date(2027, 2, 28)))
        await session.flush()
        async with client_of(session, tenant) as client:
            await client.post("/tenant/years", json={"year": 2025, "track": "monitoring"})
            before = await stored(session, tenant)
            for change in ({"eval_year": 2027}, {"name": "다른 대학"}, {"sido": "부산광역시"}, {"school_type": "COLLEGE"}):
                r = await client.put("/tenant/config", headers=PAST, json=change)
                assert r.status_code == 409, (change, r.text)
            visa = await client.post("/uploads/visa/commit", headers=PAST, files={"file": ("v.xlsx", b"x")})
            assert visa.status_code == 409 and "비자 자료는" in visa.json()["detail"]

            preview = (await client.get("/admin/reset/preview", headers=PAST)).json()["counts"]
            assert "visa_records" not in preview and "students" in preview
            assert (await client.get("/admin/reset/preview")).json()["counts"]["visa_records"] == 1
        assert await stored(session, tenant) == before
    run_db(body)


def test_a_past_year_reset_keeps_the_current_year_and_the_visa_records(run_db) -> None:
    async def body(session):
        from api.services import tenant_reset, years

        tenant = await full_school(session)
        session.add(VisaRecord(tenant_id=tenant.id, student_no="V1", visa_type="D-2", expiry_date=date(2027, 2, 28)))
        await session.flush()
        before = await stored(session, tenant)
        await years.start(session, tenant.id, 2025, "monitoring")
        await years.choose(session, tenant.id, 2025)
        await write(session, tenant, rich_data())
        deleted, _ = await tenant_reset.reset(session, tenant, None)
        assert deleted["students"] > 0 and "visa_records" not in deleted
        await years.leave(session, tenant.id)
        assert tenant.eval_year == 2026
        assert await stored(session, tenant) == before
        assert await session.scalar(select(VisaRecord.student_no).where(VisaRecord.tenant_id == tenant.id)) == "V1"
    run_db(body)


def test_a_file_of_another_year_is_warned_about(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            await client.post("/tenant/years", json={"year": 2025, "track": "monitoring"})
            past, now = [(await client.get("/uploads/student-info/template", headers=h)).content for h in (PAST, None)]
            for content, headers, warned in ((past, PAST, False), (past, None, True), (now, None, False)):
                r = await client.post("/uploads/student-info/validate", headers=headers,
                                      files={"file": ("f.xlsx", content)})
                assert any("평가연도 2025 양식입니다" in w for w in r.json()["replace"]["warnings"]) is warned
            await upload(client, "student-info", STUDENT_HEADERS, [student_row("202500001")], PAST)
            fees = book(FEE, [fee("202500001", term="2026년도 1학기")])
            r = await client.post("/uploads/tuition/validate", headers=PAST, files={"file": ("f.xlsx", fees)})
            assert any("산출 학기(2024년도 2학기, 2025년도 1학기)가 없습니다" in w for w in r.json()["replace"]["warnings"])
            ws = load_workbook(io.BytesIO(past)).active
            assert "평가연도 2025" in ws["A1"].value and "2024.3.1" in ws["A2"].value
            forms = {f["code"]: f for f in (await client.get("/uploads/forms", headers=PAST)).json()}
            terms = next(c["choices"] for c in forms["6"]["columns"] if c["key"] == "semester")
            assert terms == ["2024년도 2학기", "2025년도 1학기"]
    run_db(body)


def test_an_empty_past_year_is_not_in_the_history(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            await client.post("/tenant/years", json={"year": 2025, "track": "monitoring"})
            await client.get("/ieqas/verdict", headers=PAST)  # calculates the empty year
            assert [r["year"] for r in (await client.get("/indicators/history/years")).json()] == ["2026"]
            labels = {p["label"] for s in (await client.get("/indicators/trends")).json().values() for p in s}
            assert labels == {"2026"}
            await upload(client, "student-info", STUDENT_HEADERS, [student_row("202500001")], PAST)
            assert [r["year"] for r in (await client.get("/indicators/history/years")).json()] == ["2026", "2025"]
    run_db(body)


def test_form_texts_move_with_the_year() -> None:
    assert for_year(FORMS["1"], 2026) is FORMS["1"]
    one, six, eight = (for_year(FORMS[c], 2025) for c in "168")
    assert one.description.startswith("2024.3.1 이후")
    assert (one.column("student_no").example, one.column("admission_date").example) == ("202500001", "2025-03-02")
    assert six.column("semester").choices == ("2024년도 2학기", "2025년도 1학기")
    assert six.column("billed_amount").example == 4500000
    assert eight.column("term").help == "24년도 1학기 → 24년도 2학기 순으로 적습니다"
