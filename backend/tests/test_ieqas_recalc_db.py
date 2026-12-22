"""The CMS adapter (api/services/ieqas_recalc.py) and the /ieqas API against a real Postgres.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import dataclasses
import hashlib
import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select, text

from api.services import ieqas_recalc
from api.services import ieqas_vocab as vocab
from ieqas.calc.dropout import DropoutClaimIn
from ieqas.calc.illegal_stay import IllegalStayIn
from ieqas.calc.language import AttendanceIn, LangClaimIn
from ieqas.pipeline import TenantData
from models import (
    AttendanceRecord,
    ClaimEvidenceFile,
    DeptFieldMap,
    DisclosureValue,
    DomesticTuitionInput,
    ExemptionRecord,
    IllegalStayConfirmation,
    IndicatorResult,
    LanguageScore,
    LawEducationCompletion,
    LawEducationSession,
    Student,
    Tenant,
    TuitionRecord,
    VerdictResult,
)
from tests import ieqas_sample as sample

pytestmark = pytest.mark.db

STAGE_KEYS = {
    (code, applicant, stage)
    for code, applicant in [("ILLEGAL_STAY", None), ("DROPOUT_RATE", None), ("TUITION_BURDEN", None),
                            ("KOREAN_LAW_EDU", None), ("LANGUAGE", "NEW"), ("LANGUAGE", "ENROLLED")]
    for stage in ("before", "after")
}


async def make_school(session, **kw) -> Tenant:
    tenant = Tenant(
        slug=f"t-{uuid.uuid4().hex[:10]}", name="테스트대학교", school_type=kw.pop("school_type", "4YEAR"),
        certification_status=kw.pop("certification_status", "CERTIFIED"), region=kw.pop("region", "METRO"),
        enrollment_count=10,
        track=kw.pop("track", "monitoring"), sido=kw.pop("sido", "서울특별시"), eval_year=kw.pop("eval_year", 2026),
        **{k: v for k, v in sample.SETTINGS.items() if k != "is_capital"} | kw,
    )
    session.add(tenant)
    await session.flush()
    return tenant


async def write(session, tenant: Tenant, data: TenantData) -> None:
    """Store core inputs as the CMS rows they come from (the inverse of load_data)."""
    t = {"tenant_id": tenant.id}
    for s in data.students.values():
        session.add(Student(
            **t, student_no=s.student_no, name=s.name, nationality=s.nationality or None,
            department=s.department or None, field_group=s.field_group or None,
            degree_program=vocab.from_core(vocab.DEGREE_PROGRAM, s.program_level),
            admission_kind=vocab.from_core(vocab.ADMISSION_KIND, s.admission_kind),
            admission_term=s.admission_term, admission_date=s.admission_date,
            entry_track=vocab.from_core(vocab.ENTRY_TRACK, s.entry_track),
            academic_status=vocab.from_core(vocab.ACADEMIC_STATUS, s.enrollment_status),
            status_changed_on=s.status_changed_on, english_country=s.english_country,
        ))
    await session.flush()  # students first: the form tables reference them
    for r in data.tuition:
        session.add(TuitionRecord(
            **t, row_no=r.row_no, student_no=r.student_no, semester=r.semester, billed_amount=r.billed_amount,
            paid_date=r.paid_date, payment_method=r.payment_method, refunded_or_leave=r.refunded_or_leave,
            scholarship=r.scholarship_amount, scholarship_type=r.scholarship_type,
            scholarship_paid_date=r.scholarship_paid_date, note=r.note, is_claim=r.is_claim,
            refunded=r.refunded, returned_on=r.returned_on, scholarship_confirmed=r.scholarship_confirmed,
            scholarship_settled=r.scholarship_settled,
        ))
    for d in data.domestic:
        session.add(DomesticTuitionInput(**t, semester=d.semester, student_count=d.student_count,
                                         tuition_total=d.tuition_total, scholarship_total=d.scholarship_total))
    for p in data.law_programs:
        session.add(LawEducationSession(**t, session_no=p.program_id, name=p.name, education_date=p.edu_date,
                                        minutes=p.minutes, mandatory_included=p.topic_required_included))
    for a in data.law_attendance:
        session.add(LawEducationCompletion(**t, row_no=a.row_no, student_no=a.student_no, session_no=a.program_id,
                                           completed=a.completed, is_claim=a.is_claim))
    for s in data.scores:
        session.add(LanguageScore(**t, row_no=s.row_no, student_no=s.student_no, test_family=s.test_family,
                                  score=s.score, grade=s.grade, test_date=s.test_date))
    for indicator, claims in (("lang_new", data.claims_new), ("lang_enrolled", data.claims_enrolled)):
        for c in claims:
            session.add(ExemptionRecord(**t, indicator=indicator, student_no=c.student_no, code=c.code,
                                        status=c.status, other_reason=c.other_reason))
    for c in data.claims_dropout:
        session.add(ExemptionRecord(**t, indicator="dropout", student_no=c.student_no, code=c.code, term=c.term,
                                    other_reason=c.other_reason))
    for a in data.attendance.values():
        session.add(AttendanceRecord(**t, student_no=a.student_no, attendance_rate=a.attendance_rate, gpa=a.gpa,
                                     gpa_letter=a.gpa_letter))
    for i in data.illegal:
        session.add(IllegalStayConfirmation(**t, student_no=i.student_no, confirmed_date=i.confirmed_on,
                                            confirmed=True))
    for indicator, student_no in data.evidence:
        session.add(ClaimEvidenceFile(**t, indicator=indicator, student_no=student_no, file_name="e.pdf",
                                      content_type="application/pdf", size_bytes=1,
                                      sha256=hashlib.sha256(b"x").hexdigest(), content=b"x"))
    if data.dropout is not None:
        d = data.dropout
        session.add(DisclosureValue(**t, indicator="dropout", title_year=2025, base_year=2025, enrolled=d.enrolled,
                                    dropped=d.dropped, claimed_enrolled=d.claimed_enrolled,
                                    claimed_dropped=d.claimed_dropped))
    await session.flush()


def rich_data() -> TenantData:
    """The sample school plus a row on every remaining input, to cover each branch of load_data."""
    data = sample.sample_data()
    data.attendance = {"S05": AttendanceIn("S05", Decimal("92.50"), Decimal("3.10"), None)}
    data.illegal = [IllegalStayIn("S09", date(2025, 6, 1))]
    data.claims_enrolled = [LangClaimIn("S06", 3, other_reason="사회통합 4단계", has_evidence=True)]
    data.claims_dropout = [DropoutClaimIn("X99", 2, term="2025-1", has_evidence=False)]
    data.evidence = {("tuition", "S01"), ("lang_enrolled", "S06")}
    data.tuition[1] = dataclasses.replace(data.tuition[1], is_claim=True, claim_evidence=True)
    return data


def test_load_data_round_trips_core_inputs(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        expected = rich_data()
        await write(session, tenant, expected)
        loaded = await ieqas_recalc.load_data(session, tenant, await ieqas_recalc.load_ruleset(session, tenant))
        for f in dataclasses.fields(TenantData):
            assert getattr(loaded, f.name) == getattr(expected, f.name), f.name

    run_db(body)


def test_settings_and_capital(run_db) -> None:
    async def body(session):
        seoul = await make_school(session)
        busan = await make_school(session, sido="부산광역시", region="METRO")  # sido wins over the old column
        unset = await make_school(session, sido=None, region="METRO")
        for tenant, capital in ((seoul, True), (busan, False), (unset, True)):
            rules = await ieqas_recalc.load_ruleset(session, tenant)
            ctx = ieqas_recalc.context_for(tenant, rules)
            assert ctx.is_capital is capital
            assert ctx.school_type == "univ4" and ctx.track == "monitoring"
            assert ctx.enrolled_foreign_count == 10

    run_db(body)


def test_school_override_beats_national_rule(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        rules = await ieqas_recalc.load_ruleset(session, tenant)
        national = rules.get("LAW_EDU")
        await session.execute(text(
            "INSERT INTO rule_configs (tenant_id, rule_key, indicator, track, school_type, course_type, year, "
            "comparator, value, unit, outcome) VALUES (:t, 'LAW_EDU.override', 'LAW_EDU', 'monitoring', '*', "
            "'degree', 2026, 'gte', 70, '%', 'pass')"), {"t": tenant.id})
        other = await make_school(session)
        assert (await ieqas_recalc.load_ruleset(session, tenant)).get("LAW_EDU").value == Decimal(70)
        assert (await ieqas_recalc.load_ruleset(session, other)).get("LAW_EDU").value == national.value

    run_db(body)


def test_recalculate_stores_both_stages_and_verdict(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, sample.sample_data())
        # an old yearly result (stage NULL) for the same indicator must survive
        session.add(IndicatorResult(tenant_id=tenant.id, indicator_code="TUITION_BURDEN", eval_year=2026,
                                    calculated_value=Decimal("12.34"), passed=False))
        await session.flush()

        calc = await ieqas_recalc.recalculate(session, tenant)

        rows = (await session.scalars(select(IndicatorResult).where(IndicatorResult.tenant_id == tenant.id))).all()
        stored = {(r.indicator_code, r.applicant_type, r.stage): r for r in rows}
        assert set(stored) == STAGE_KEYS | {("TUITION_BURDEN", None, None)}
        assert stored[("TUITION_BURDEN", None, None)].calculated_value == Decimal("12.34")

        tuition = stored[("TUITION_BURDEN", None, "before")]
        assert tuition.calculated_value == sample.EXPECTED[("tuition", "before")]
        assert (tuition.judgment, tuition.passed, tuition.status) == ("met", True, "ok")
        assert tuition.detail["cells"] == sample.EXPECTED_TUITION_CELLS
        assert tuition.track == "monitoring" and tuition.eval_year == 2026 and tuition.course_type == "degree"
        assert stored[("KOREAN_LAW_EDU", None, "before")].calculated_value == sample.EXPECTED[("law_edu", "before")]
        assert stored[("LANGUAGE", "NEW", "after")].calculated_value == sample.EXPECTED[("lang_new", "after")]
        assert stored[("DROPOUT_RATE", None, "after")].judgment == "met"
        assert stored[("ILLEGAL_STAY", None, "after")].detail["detail"]["source"] == "official"

        verdict = (await session.scalars(select(VerdictResult).where(VerdictResult.tenant_id == tenant.id))).one()
        assert verdict.verdict == "pass" == calc.verdict.verdict
        assert (verdict.track, verdict.eval_year) == ("monitoring", 2026)
        assert verdict.detail["counts"] == sample.EXPECTED_COUNTS

        await ieqas_recalc.recalculate(session, tenant)  # a second run replaces, never adds
        count = (await session.execute(text(
            "SELECT count(*) FILTER (WHERE stage IS NOT NULL), count(*) FILTER (WHERE stage IS NULL) "
            "FROM indicator_results WHERE tenant_id = :t"), {"t": tenant.id})).one()
        assert tuple(count) == (12, 1)
        assert (await session.scalar(text("SELECT count(*) FROM verdict_results WHERE tenant_id = :t"),
                                     {"t": tenant.id})) == 1

    run_db(body)


def test_survey_school_without_data(run_db) -> None:
    async def body(session):
        tenant = await make_school(session, track="survey", certification_status="NOT_CERTIFIED")
        calc = await ieqas_recalc.recalculate(session, tenant)
        assert calc.outcomes["dropout"] is None
        assert calc.verdict.verdict == "incomplete"
        video = await session.scalar(select(IndicatorResult).where(
            IndicatorResult.tenant_id == tenant.id, IndicatorResult.indicator_code == "VIDEO30",
            IndicatorResult.stage == "after"))
        assert video.status == "missing_input" and video.passed is None

    run_db(body)


def test_rows_from_before_v23_still_calculate(run_db) -> None:
    """WO-15: students without the v2.3 fields and the old form columns load and recalculate."""
    async def body(session):
        tenant = await make_school(session)
        t = {"tenant_id": tenant.id}
        session.add_all([
            Student(**t, student_no="L01", name="이전학생1", nationality="베트남", department="경영학과",
                    academic_status="ENROLLED", degree_program="UNDERGRAD"),
            Student(**t, student_no="L02", name="이전학생2", academic_status="LEAVE"),
            DeptFieldMap(**t, department="경영학과", field_group="인문사회"),
            LawEducationSession(**t, session_no="OLD1", topic="법령 기초", education_date=date(2025, 5, 2), hours=2),
            LawEducationSession(**t, session_no="OLD2", topic="날짜 없음"),
        ])
        await session.flush()
        session.add_all([
            TuitionRecord(**t, student_no="L01", tuition_paid=Decimal(3_000_000), scholarship=Decimal(100_000)),
            LawEducationCompletion(**t, student_no="L01", completed=True, session_no="OLD1"),
        ])
        await session.flush()

        rules = await ieqas_recalc.load_ruleset(session, tenant)
        data = await ieqas_recalc.load_data(session, tenant, rules)
        l01 = data.students["L01"]
        assert (l01.program_level, l01.enrollment_status, l01.field_group) == ("학부", "재학", "인문사회")
        assert (l01.admission_kind, l01.admission_term, l01.entry_track) == (None, None, None)
        assert data.students["L02"].enrollment_status == "휴학"
        assert [(p.program_id, p.name, p.minutes) for p in data.law_programs] == [("OLD1", "법령 기초", 120)]
        (tuition,) = data.tuition
        assert (tuition.row_no, tuition.semester, tuition.billed_amount, tuition.scholarship_amount) == \
            (1, "", None, 100_000)
        assert data.law_attendance[0].row_no == 1

        calc = await ieqas_recalc.recalculate(session, tenant)
        assert calc.verdict.items, "the verdict still lists every indicator"

    run_db(body)


def test_quiet_recalc_never_breaks_the_caller(run_db) -> None:
    async def body(session):
        ok = await make_school(session)
        no_rules = await make_school(session, eval_year=2031)
        assert (await ieqas_recalc.recalculate_quietly(session, ok.id))["ok"] is True
        failed = await ieqas_recalc.recalculate_quietly(session, no_rules.id)
        assert failed["ok"] is False and "rule" in failed["error"]
        assert await session.scalar(text("SELECT 1")) == 1  # the transaction is still usable
        assert await session.scalar(select(VerdictResult.verdict).where(VerdictResult.tenant_id == ok.id))

    run_db(body)


def test_api(run_db) -> None:
    import httpx

    from api.deps import get_current_tenant_id
    from database import get_db
    from main import app

    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, sample.sample_data())

        async def db():
            yield session

        app.dependency_overrides[get_db] = db
        app.dependency_overrides[get_current_tenant_id] = lambda: tenant.id
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
                verdict = (await client.get("/ieqas/verdict")).json()
                assert (verdict["verdict"], verdict["eval_year"]) == ("pass", 2026)

                indicators = (await client.get("/ieqas/indicators")).json()
                assert [i["indicator"] for i in indicators] == \
                    ["illegal_stay", "dropout", "tuition", "law_edu", "lang_new", "lang_enrolled"]
                tuition = indicators[2]
                assert tuition["before"]["ratio"] == "97.22" and tuition["before"]["numerator"] == "35000"
                assert tuition["after"]["cells"] == sample.EXPECTED_TUITION_CELLS

                detail = (await client.get("/ieqas/indicators/law_edu")).json()
                assert detail["before"]["ratio"] == "83.33" and detail["programs"][0]["program_id"] == "P1"
                assert (await client.get("/ieqas/indicators/video30")).status_code == 404  # not a 모니터링 indicator
                assert (await client.get("/ieqas/indicators/visa")).status_code == 404

                again = await client.post("/ieqas/recalculate")
                assert again.status_code == 200 and again.json()["verdict"] == "pass"
        finally:
            app.dependency_overrides.clear()

    run_db(body)


def test_old_endpoints_refresh_v23(run_db) -> None:
    """Saving settings and POST /admin/recalc-all also recalculate v2.3, and say how it went."""
    from types import SimpleNamespace

    import httpx

    from api.deps import get_current_tenant_id, require_active
    from database import get_db
    from main import app

    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, sample.sample_data())

        async def db():
            yield session

        app.dependency_overrides[get_db] = db
        app.dependency_overrides[get_current_tenant_id] = lambda: tenant.id
        app.dependency_overrides[require_active] = lambda: SimpleNamespace(id=None, tenant_id=tenant.id)
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
                saved = await client.put("/tenant/config", json={"name": "테스트대학교"})
                assert saved.status_code == 200, saved.text
                assert saved.json()["ieqas"] == {"ok": True, "verdict": "pass", "label": "인증 유지 요건 충족 (예상)"}

                ran = await client.post("/admin/recalc-all")
                assert ran.status_code == 200 and ran.json()["ieqas"]["ok"] is True
        finally:
            app.dependency_overrides.clear()
        assert await session.scalar(select(VerdictResult.verdict).where(VerdictResult.tenant_id == tenant.id)) == "pass"

    run_db(body)
