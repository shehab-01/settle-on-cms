"""평가연도 on the raw data (migration 0036, models/years.py, api/services/years.py): one year never reads, replaces or
deletes another year's rows.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError

from api.services import ieqas_recalc, tenant_reset
from api.services import ieqas_upload as up
from api.services.years import YEAR_SETTINGS, on_roster, switch_year
from database import Base
from models import (
    AttendanceRecord,
    IndicatorResult,
    LanguageScore,
    Student,
    Tenant,
    TenantYear,
    TuitionRecord,
    UploadBatch,
    VerdictResult,
    VisaRecord,
)
from models.years import YearScoped
from tests.test_ieqas_recalc_db import make_school, rich_data, write
from tests.test_ieqas_screens_db import api
from tests.test_ieqas_upload_db import STUDENT_HEADERS, add_students, analyze, book, count, student_row

pytestmark = pytest.mark.db

YEAR_MODELS = sorted((m.class_ for m in Base.registry.mappers if issubclass(m.class_, YearScoped)),
                     key=lambda m: m.__tablename__)
NOT_BY_YEAR = {"visa_records", "visa_change_requests", "counseling_records", "complaints"}  # kept by 학번 or date


async def rows_of(session, tenant, year: int) -> dict[str, list]:
    """Every raw-data row of one year, read past the ORM filter."""
    out = {}
    for model in YEAR_MODELS:
        t = model.__table__
        rows = await session.execute(select(t).where(t.c.tenant_id == tenant.id, t.c.eval_year == year).order_by(t.c.id))
        out[t.name] = [tuple(r) for r in rows]
    return out


async def rules_for(session, year: int) -> None:
    """The 2026 national rules, copied to a year that has none."""
    columns = ", ".join(c.name for c in Base.metadata.tables["rule_configs"].c
                        if c.name not in ("id", "year", "created_at", "updated_at"))
    await session.execute(text(f"INSERT INTO rule_configs (year, {columns}) SELECT :y, {columns} FROM rule_configs "
                               "WHERE year = 2026 AND tenant_id IS NULL"), {"y": year})


async def two_years(session) -> Tenant:
    """A school with full 2026 data and results, now working on an empty 2025."""
    tenant = await make_school(session)
    await write(session, tenant, rich_data())
    session.add(UploadBatch(tenant_id=tenant.id, template_code="STUDENT_INFO", meta={"form": "1"}, total_count=1,
                            success_count=1, error_count=0, uploaded_at=func.now()))
    await ieqas_recalc.recalculate(session, tenant)
    await rules_for(session, 2025)
    await switch_year(session, tenant, 2025)
    return tenant


def test_every_table_of_form_data_has_a_year() -> None:
    for table in Base.metadata.sorted_tables:
        if "student_no" in table.c:
            assert ("eval_year" in table.c) is (table.name not in NOT_BY_YEAR), table.name
    for model in YEAR_MODELS:
        column = model.__table__.c.eval_year
        assert not column.nullable and column.server_default is None, model.__tablename__  # a missed insert must fail


def test_another_year_starts_empty_and_the_first_is_unchanged(run_db) -> None:
    async def body(session):
        tenant = await two_years(session)
        before = await rows_of(session, tenant, 2026)
        assert all(before[t] for t in ("students", "tuition_records", "language_scores", "exemption_records"))
        for model in YEAR_MODELS:
            assert await count(session, model, model.tenant_id == tenant.id) == 0, model.__tablename__

        # the same 학번 may exist in both years, with its own data
        first = before["students"][0]
        no = next(v for v in first if isinstance(v, str) and v.startswith("S"))
        await add_students(session, tenant, no, "N1")
        session.add(TuitionRecord(tenant_id=tenant.id, student_no=no, semester="2025-1", billed_amount=1))
        await session.execute(update(Student).where(Student.tenant_id == tenant.id).values(department="바뀐학과"))
        joined = (await session.execute(select(Student.department, TuitionRecord.billed_amount).join(
            Student, (Student.tenant_id == TuitionRecord.tenant_id) & (Student.student_no == TuitionRecord.student_no))
            .where(TuitionRecord.tenant_id == tenant.id))).all()
        assert joined == [("바뀐학과", 1)]
        await session.execute(delete(Student).where(Student.tenant_id == tenant.id))
        assert await count(session, TuitionRecord, TuitionRecord.tenant_id == tenant.id) == 0  # with its student
        assert await rows_of(session, tenant, 2026) == before
        total = await session.scalar(select(func.count()).select_from(Student).where(Student.tenant_id == tenant.id),
                                     execution_options={"all_years": True})
        assert total == len(before["students"])

    run_db(body)


def test_calculation_and_results_are_per_year(run_db) -> None:
    async def body(session):
        tenant = await two_years(session)
        results = select(IndicatorResult.indicator_code, IndicatorResult.applicant_type, IndicatorResult.stage,
                         IndicatorResult.calculated_value, IndicatorResult.judgment).where(
            IndicatorResult.tenant_id == tenant.id, IndicatorResult.eval_year == 2026).order_by(
            IndicatorResult.indicator_code, IndicatorResult.applicant_type, IndicatorResult.stage)
        first = (await session.execute(results)).all()
        await ieqas_recalc.recalculate(session, tenant)  # 2025: no data
        assert (await session.execute(results)).all() == first
        verdicts = dict((await session.execute(select(VerdictResult.eval_year, VerdictResult.verdict).where(
            VerdictResult.tenant_id == tenant.id))).all())
        assert verdicts[2025] == "incomplete" and verdicts[2026] != "incomplete"

        await switch_year(session, tenant, 2026)
        await ieqas_recalc.recalculate(session, tenant)
        assert (await session.execute(results)).all() == first

    run_db(body)


def test_uploads_replace_only_the_current_year(run_db) -> None:
    async def body(session):
        tenant = await two_years(session)
        before = await rows_of(session, tenant, 2026)
        for names in (["하나", "둘"], ["하나", None]):  # the second upload removes a student of 2025
            content = book(STUDENT_HEADERS, [student_row(f"S0{i}", n) for i, n in enumerate(names, 1) if n])
            a = await analyze(session, tenant, "student-info", content)
            assert a.replace["existing"] == (0 if names[1] else 2)
            await up.commit(session, tenant, a, uploader="담당자", acknowledged=True)
        scores = book(["학번", "구분", "시험종류", "등급", "취득일"], [["S01", "신입", "TOPIK", "4급", "2025-01-10"]])
        a = await analyze(session, tenant, "topik", scores)
        assert a.replace["existing"] == 0 and a.replace["current"] is None, a.replace
        if not a.blockers:
            await up.commit(session, tenant, a, uploader="담당자", acknowledged=True)
            assert await count(session, LanguageScore, LanguageScore.tenant_id == tenant.id) == 1
        assert list(await session.scalars(select(Student.name).where(Student.tenant_id == tenant.id))) == ["하나"]
        assert await rows_of(session, tenant, 2026) == before

    run_db(body)


def test_reset_deletes_only_the_current_year(run_db) -> None:
    async def body(session):
        tenant = await two_years(session)
        before = await rows_of(session, tenant, 2026)
        await add_students(session, tenant, "N1", "N2")
        await ieqas_recalc.recalculate(session, tenant)
        counts = await tenant_reset.counts(session, tenant)
        assert counts["students"] == 2 and counts["tuition_records"] == 0 and counts["verdict_results"] == 1
        deleted, backup = await tenant_reset.reset(session, tenant, None)
        assert deleted == counts == backup.table_counts
        assert await count(session, Student, Student.tenant_id == tenant.id) == 0
        assert await rows_of(session, tenant, 2026) == before
        assert list(await session.scalars(select(VerdictResult.eval_year).where(
            VerdictResult.tenant_id == tenant.id))) == [2026]

    run_db(body)


def test_settings_follow_the_year(run_db) -> None:
    async def body(session):
        tenant = await make_school(session, domestic_avg_net_tuition=Decimal("7123456.50"))
        first = {f: getattr(tenant, f) for f in YEAR_SETTINGS}
        async with api(session, tenant) as client:
            form = (await client.get("/tenant/config")).json()  # the screen sends every field back
            form = {k: v for k, v in form.items() if k not in ("slug", "student_count", "is_capital", "sido_choices")}
            r = await client.put("/tenant/config", json={**form, "eval_year": 2025, "track": "survey",
                                                         "total_foreign_count": 77})
            assert r.status_code == 200, r.text
            assert (tenant.eval_year, tenant.track, tenant.total_foreign_count) == (2025, "survey", 77)
            assert tenant.enrolled_foreign_count == first["enrolled_foreign_count"]  # a new year starts with the same

            r = await client.put("/tenant/config", json={**form, "eval_year": 2026, "track": "survey",
                                                         "total_foreign_count": 77, "name": "새이름대학교"})
            assert r.status_code == 200, r.text  # only the year (and the name) changed on the screen
            assert {f: getattr(tenant, f) for f in YEAR_SETTINGS} == first
            assert (tenant.eval_year, tenant.name) == (2026, "새이름대학교")

            r = await client.put("/tenant/config", json={"eval_year": 2025, "total_foreign_count": 80})
            assert (tenant.track, tenant.total_foreign_count) == ("survey", 80)  # 2025's own, and the change just made
            assert (await client.put("/tenant/config", json={"eval_year": 1999})).status_code == 422
        assert await count(session, TenantYear, TenantYear.tenant_id == tenant.id) == 2

    run_db(body)


def test_an_insert_without_a_year_fails(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        for statement in (pg_insert(Student), insert(Student.__table__)):
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await session.execute(statement.values(tenant_id=tenant.id, student_no="A1", name="가",
                                                           academic_status="ENROLLED"))

    run_db(body)


def test_visa_records_stay_with_the_student_but_follow_the_roster(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "A1", "B1")
        for no in ("A1", "B1"):
            session.add(VisaRecord(tenant_id=tenant.id, student_no=no, expiry_date=date.today() + timedelta(days=3)))
            session.add(AttendanceRecord(tenant_id=tenant.id, student_no=no, attendance_rate=90))
        await session.flush()
        await session.execute(delete(Student).where(Student.tenant_id == tenant.id, Student.student_no == "B1"))
        assert await count(session, AttendanceRecord, AttendanceRecord.tenant_id == tenant.id) == 1
        assert await count(session, VisaRecord, VisaRecord.tenant_id == tenant.id) == 2
        assert await count(session, VisaRecord, VisaRecord.tenant_id == tenant.id, on_roster(VisaRecord)) == 1
        async with api(session, tenant) as client:
            notes = {n["id"]: n for n in (await client.get("/notifications")).json()}
            assert "1" in str(notes["visa"]) and "2명" not in str(notes["visa"])
            assert len((await client.get("/visa/list")).json()) == 1

    run_db(body)
