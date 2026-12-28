"""Official form uploads in the CMS (api/services/ieqas_upload.py, /uploads API) against a real Postgres.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import io
from datetime import date
from types import SimpleNamespace

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select

from api.services import ieqas_upload as up
from models import (
    AttendanceRecord,
    ExemptionRecord,
    LanguageScore,
    LawEducationCompletion,
    LawEducationSession,
    Student,
    TuitionRecord,
    VisaRecord,
)
from models.operations import UploadBatch, UploadMappingProfile
from tests.test_ieqas_recalc_db import make_school

pytestmark = pytest.mark.db

STUDENT_HEADERS = ["학번", "성명", "과정구분", "입학구분", "입학유형", "입학학기", "학적상태"]


def book(headers: list, rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def student_row(no: str, name: str = "학생", status: str = "재학") -> list:
    return [no, name, "학부", "신입", "1.한국어트랙-비예체능계열", "2025년도 2학기", status]


async def add_students(session, tenant, *nos: str, **kw) -> None:
    for no in nos:
        session.add(Student(tenant_id=tenant.id, student_no=no, name=f"학생{no}", degree_program="UNDERGRAD",
                            admission_kind="FRESHMAN", entry_track="KO_GENERAL", admission_term="2025-2",
                            academic_status="ENROLLED", **kw))
    await session.flush()


async def analyze(session, tenant, slug: str, content: bytes, **kw) -> up.Analysis:
    return await up.analyze(session, tenant, up.official_form(slug), content, "upload.xlsx", **kw)


async def count(session, model, *where) -> int:
    return await session.scalar(select(func.count()).select_from(model).where(*where))


def test_form1_applies_in_place_and_keeps_cms_records(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "A1", "B1", email="kept@example.com")
        for no in ("A1", "B1"):
            session.add(VisaRecord(tenant_id=tenant.id, student_no=no, expiry_date=date(2027, 1, 1)))
            session.add(AttendanceRecord(tenant_id=tenant.id, student_no=no, attendance_rate=90))
        await session.flush()
        a_id = await session.scalar(select(Student.id).where(Student.tenant_id == tenant.id, Student.student_no == "A1"))

        content = book(STUDENT_HEADERS, [student_row("A1", "새이름"), student_row("C1", "신입생")])
        a = await analyze(session, tenant, "student-info", content)
        assert a.preview == {"insert": 1, "update": 1, "delete": 1}
        # WO-U1: the deletion (with B1's attendance record) is a warning that must be acknowledged
        assert a.replace["summary"] == "기존 학생 2명이 이 파일의 2명으로 바뀝니다 (새로 추가 1 · 갱신 1 · 삭제 1)"
        assert a.replace["warnings"] == ["파일에 없는 학생 1명이 삭제됩니다 (그 학생의 등록금·언어성적 등 기록 1건 포함)"]
        with pytest.raises(up.NeedsAcknowledgement):
            await up.commit(session, tenant, a, uploader="담당자")

        result = await up.commit(session, tenant, a, uploader="담당자", acknowledged=True)
        assert result["replaced"]["delete"] == 1 and result["ieqas"]["ok"] in (True, False)
        students = {s.student_no: s for s in (await session.scalars(
            select(Student).where(Student.tenant_id == tenant.id))).all()}
        assert set(students) == {"A1", "C1"}
        a1 = students["A1"]
        assert (a1.id, a1.name, a1.email) == (a_id, "새이름", "kept@example.com")  # e-mail column not in the file
        assert await count(session, AttendanceRecord, AttendanceRecord.tenant_id == tenant.id) == 1  # B1's went too
        assert await count(session, VisaRecord, VisaRecord.tenant_id == tenant.id) == 2  # kept by 학번 (WO-U8)
        batch = await session.scalar(select(UploadBatch).where(UploadBatch.tenant_id == tenant.id))
        assert (batch.template_code, batch.meta["form"], batch.total_count) == ("STUDENT_INFO", "1", 2)

    run_db(body)


def test_form1_cms_columns_and_lengths(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        content = book([*STUDENT_HEADERS, "국적코드", "이메일", "지도교수"], [
            [*student_row("A1"), "VNM", "a1@example.com", "김교수"],
            [*student_row("A2"), "KORE", "a2@example.com", None],
            [*student_row("A3"), "CHN", "not-an-email", None],
        ])
        a = await analyze(session, tenant, "student-info", content)
        errors = {r.parsed.row_no: r.parsed.errors for r in a.error_rows}
        assert set(errors) == {3, 4}
        assert "3자까지" in errors[3][0] and "이메일" in errors[4][0]
        assert not up.analysis_body(a)["can_confirm"]
        with pytest.raises(up.ConfirmBlocked):
            await up.commit(session, tenant, a, uploader="담당자")

        a = await analyze(session, tenant, "student-info", book([*STUDENT_HEADERS, "국적코드", "이메일", "지도교수"],
                                                                [[*student_row("A1"), "VNM", "a1@example.com", "김교수"]]))
        await up.commit(session, tenant, a, uploader="담당자")
        s = await session.scalar(select(Student).where(Student.tenant_id == tenant.id))
        assert (s.nationality_code, s.email, s.advisor_professor) == ("VNM", "a1@example.com", "김교수")

    run_db(body)


def test_form6_unknown_student_blocks_and_error_rows_download(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1")
        content = book(["학번", "학기", "등록금 고지액", "납부일자"], [["S1", "2025년도 2학기", 4000000, "2025-08-25"],
                                                            ["S9", "2025년도 2학기", 4000000, "2025-08-25"]])
        a = await analyze(session, tenant, "tuition", content)
        assert [r.result for r in a.rows] == ["미입력", "오류"]  # no 납부방식, 환불여부 column (WO-18)
        assert sorted(a.rows[0].missing) == ["payment_method", "refunded"]
        assert "양식 1)에 없는 학번: S9" in a.rows[1].parsed.errors[0]
        body_ = up.analysis_body(a)
        assert (body_["total"], body_["valid"], body_["error"], body_["can_confirm"]) == (2, 1, 1, False)
        with pytest.raises(up.ConfirmBlocked):
            await up.commit(session, tenant, a, uploader="담당자")

        ws = load_workbook(io.BytesIO(up.errors_workbook(a))).active
        rows = list(ws.iter_rows(values_only=True))
        assert rows[0] == ("행", "학번", "학기", "등록금 고지액", "납부일자", "오류", "경고")
        assert rows[1][:2] == (3, "S9") and "S9" in rows[1][5]

    run_db(body)


def test_form6_replaces_and_stores_semester_rows(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1", "S2")
        session.add(TuitionRecord(tenant_id=tenant.id, student_no="S2", semester="2025-2", billed_amount=1))
        await session.flush()
        content = book(["학번", "학기", "등록금 고지액", "납부일자", "환불여부", "장학금 수혜액", "장학금 구분", "결산서 반영"], [
            ["S1", "2025년도 2학기", 4000000, "2025-08-25", "N", 1000000, "성적우수", "Y"],
            ["S1", "2026년도 1학기", 4000000, "2026-02-20", "Y", None, None, None],
        ])
        a = await analyze(session, tenant, "tuition", content)
        assert a.preview == {"insert": 2, "update": 0, "delete": 1}
        assert [r.result for r in a.rows] == ["미입력", "집계 제외"]
        assert a.rows[0].missing == ["payment_method", "scholarship_confirmed"]  # columns absent (WO-18)
        assert a.rows[0].parsed.warnings == ["장학금 지급확정 미입력: 장학금을 집계에서 뺌 (잠정)"]  # revision 9
        assert a.rows[1].reasons == ["환불"]
        await up.commit(session, tenant, a, uploader="담당자")
        rows = (await session.scalars(select(TuitionRecord).where(TuitionRecord.tenant_id == tenant.id)
                                      .order_by(TuitionRecord.row_no))).all()
        assert [(r.student_no, r.semester, r.refunded, r.scholarship_settled) for r in rows] == [
            ("S1", "2025-2", False, True), ("S1", "2026-1", True, None)]

    run_db(body)


def test_form6_wide_file_gives_two_rows(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1", "S2")
        content = book(["학번", "From 학기", "From 등록금", "To 학기", "To 등록금"], [
            ["S1", "2025년도 2학기", 4000000, "2026년도 1학기", 4100000],
            ["S2", "2025년도 2학기", 3900000, None, None],
        ])
        a = await analyze(session, tenant, "tuition", content)
        assert [r.parsed.label for r in a.rows] == ["2행 (From)", "2행 (To)", "3행 (From)"]
        assert up.analysis_body(a)["mapping"]["wide"] is True
        await up.commit(session, tenant, a, uploader="담당자")
        assert sorted(await session.scalars(select(TuitionRecord.billed_amount).where(
            TuitionRecord.tenant_id == tenant.id))) == [3900000, 4000000, 4100000]

    run_db(body)


def test_form6_paid_amounts_load_but_need_billed(run_db) -> None:
    """U-18: an amount column that holds 납부액 is stored as such; tuition cannot be confirmed without 고지액."""

    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1")
        content = book(["학번", "학기", "등록금"], [["S1", "2025년도 2학기", 3500000]])
        a = await analyze(session, tenant, "tuition", content, options={"amount_basis": "paid"})
        row = a.rows[0]
        assert (row.values["billed_amount"], row.values["paid_amount"]) == (None, 3500000)
        assert row.result == "집계 제외" and "고지액 필요" in row.reasons[0]
        await up.commit(session, tenant, a, uploader="담당자")
        r = await session.scalar(select(TuitionRecord).where(TuitionRecord.tenant_id == tenant.id))
        assert (r.billed_amount, int(r.tuition_paid)) == (None, 3500000)
        batch = await session.scalar(select(UploadBatch).where(UploadBatch.tenant_id == tenant.id))
        assert batch.meta["options"] == {"amount_basis": "paid"}

        with pytest.raises(ValueError, match="고지액"):
            await analyze(session, tenant, "tuition", content, options={"amount_basis": "net"})

    run_db(body)


def test_tuition_aggregate_needs_a_reason(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1", "S2")
        content = book(["학번", "학기", "등록금 고지액", "납부일자", "장학금 수혜액", "장학금 구분", "장학금 지급확정", "결산서 반영"], [
            ["S1", "2025년도 2학기", 4000400, "2025-08-25", 1000000, "성적우수", "Y", "Y"],
            ["S2", "2025년도 2학기", 4000000, "2025-08-25", 500000, "교외", "Y", "Y"],
        ])
        a = await analyze(session, tenant, "tuition", content, aggregate={"b": 2, "c": 8000, "d": 1500})
        items = {i["key"]: i for i in a.aggregate["items"]}
        assert {k: i["computed"] for k, i in items.items()} == {"b": 2, "c": 8000, "d": 1000}  # 교외 not counted
        assert (items["d"]["diff"], a.aggregate["differences"]) == (500, 1)
        assert any("집계 차이 1건" in b for b in a.blockers)

        a = await analyze(session, tenant, "tuition", content, aggregate={"b": 2, "c": 8000, "d": 1500},
                          aggregate_reason="교외장학금을 포함해 집계했습니다")
        assert a.blockers == []
        await up.commit(session, tenant, a, uploader="담당자")
        batch = await session.scalar(select(UploadBatch).where(UploadBatch.tenant_id == tenant.id))
        assert batch.meta["aggregate"]["reason"] == "교외장학금을 포함해 집계했습니다"

    run_db(body)


def test_form7_needs_programs_from_form9(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1", "S2")
        a9 = await analyze(session, tenant, "law-session", book(
            ["프로그램ID", "교육주제", "교육일자", "교육시간", "필수주제 포함"],
            [["P1", "한국법령 이해", "2025-05-14", 60, "Y"]]))
        await up.commit(session, tenant, a9, uploader="담당자")
        assert await count(session, LawEducationSession, LawEducationSession.tenant_id == tenant.id) == 1

        content = book(["학번", "프로그램ID", "이수여부"], [["S1", "P1", "Y"], ["S2", "P1", "Y"], ["S2", "P2", "Y"]])
        a = await analyze(session, tenant, "law-education", content, aggregate={"P1": 2})
        assert [r.result for r in a.rows] == ["정상", "정상", "오류"]
        assert "양식 9)에 없는 프로그램ID: P2" in a.rows[2].parsed.errors[0]

        content = book(["학번", "프로그램ID", "이수여부"], [["S1", "P1", "Y"], ["S2", "P1", "Y"]])
        a = await analyze(session, tenant, "law-education", content, aggregate={"P1": 2, "total": 2})
        assert a.aggregate["differences"] == 0 and a.blockers == []
        await up.commit(session, tenant, a, uploader="담당자")
        assert await count(session, LawEducationCompletion, LawEducationCompletion.tenant_id == tenant.id) == 2

    run_db(body)


def test_form8_replaces_claims_including_manual_ones(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1")
        session.add(ExemptionRecord(tenant_id=tenant.id, indicator="dropout", student_no="S1", code=3,
                                    other_reason="화면 입력", source="manual"))
        session.add(ExemptionRecord(tenant_id=tenant.id, indicator="lang_new", student_no="S1", code=1,
                                    source="manual"))
        await session.flush()
        content = book(["학번", "연도/학기", "소명내용"], [["S1", "2025년도 1학기", "2. 편입·재입학"],
                                                  ["S7", "2025년도 2학기", "1. 2학기 미만 수료자"]])
        a = await analyze(session, tenant, "dropout", content)
        assert [r.result for r in a.rows] == ["정상", "경고"]  # S7 is not in form (1): warning only
        assert a.replace["warnings"] == ["소명 입력 화면에서 입력한 소명 1건도 지워지고 이 파일의 소명으로 바뀝니다 (증빙 파일은 유지)"]
        await up.commit(session, tenant, a, uploader="담당자", acknowledged=True)
        claims = (await session.execute(select(ExemptionRecord.indicator, ExemptionRecord.student_no,
                                               ExemptionRecord.code, ExemptionRecord.source)
                                        .where(ExemptionRecord.tenant_id == tenant.id)
                                        .order_by(ExemptionRecord.indicator, ExemptionRecord.student_no))).all()
        assert [tuple(c) for c in claims] == [("dropout", "S1", 2, "upload"), ("dropout", "S7", 1, "upload"),
                                             ("lang_new", "S1", 1, "manual")]  # language claims untouched

    run_db(body)


def test_form2_scores_and_claims(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1", "S2")
        content = book(["학번", "구분", "언어능력시험", "성적취득일자", "소명코드"], [
            ["S1", "신입", "TOPIK 4급", "2025-01-10", None],
            ["S2", "신입", "미취득", None, 3],
        ])
        a = await analyze(session, tenant, "topik", content)
        assert a.error_rows == []
        await up.commit(session, tenant, a, uploader="담당자")
        scores = (await session.execute(select(LanguageScore.student_no, LanguageScore.test_family, LanguageScore.grade)
                                        .where(LanguageScore.tenant_id == tenant.id))).all()
        assert [tuple(s) for s in scores] == [("S1", "TOPIK", "4급")]
        claims = (await session.execute(select(ExemptionRecord.indicator, ExemptionRecord.code)
                                        .where(ExemptionRecord.tenant_id == tenant.id))).all()
        assert [tuple(c) for c in claims] == [("lang_new", 3)]

    run_db(body)


def honam_book(rows: list[list], amount: str = "등록금") -> bytes:
    """호남대's layout (WO-M2): "From 학기" and "To 학기" over their own columns, and no cell naming a semester."""
    return book(["학번", "성명", "From 학기", None, "To 학기", None],
                [[None, None, amount, "장학금액", amount, "장학금액"], *rows])


def test_wide_file_without_semesters_takes_the_chosen_ones(run_db) -> None:
    """WO-M2: the two 산출 학기 by default, others when the user says so, and never the same one twice."""

    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1", "S2")
        content = honam_book([["S1", "가", 4000000, None, 4100000, None], ["S2", "나", None, None, 3900000, None]])
        a = await analyze(session, tenant, "tuition", content)
        info = up.analysis_body(a)
        assert info["can_confirm"] and (info["terms"]["from"], info["terms"]["to"]) == ("2025-2", "2026-1")
        assert [c["value"] for c in info["terms"]["choices"]] == ["2025-2", "2026-1"]
        assert info["mapping"]["wide"] and info["mapping"]["columns"][4]["header"] == "To 학기 › 등록금"

        swapped = await analyze(session, tenant, "tuition", content,
                                options={"term_from": "2026-1", "term_to": "2025-2"})
        assert [(r.values["student_no"], r.values["semester"]) for r in swapped.rows] == [
            ("S1", "2026-1"), ("S1", "2025-2"), ("S2", "2025-2")]
        for bad in ({"term_from": "2026-1"}, {"term_from": "봄"}):
            with pytest.raises(up.UploadError, match="학기"):
                await analyze(session, tenant, "tuition", content, options=bad)

        await up.commit(session, tenant, a, uploader="담당자")
        rows = await session.execute(select(TuitionRecord.student_no, TuitionRecord.semester).where(
            TuitionRecord.tenant_id == tenant.id).order_by(TuitionRecord.row_no, TuitionRecord.semester))
        assert [tuple(r) for r in rows] == [("S1", "2025-2"), ("S1", "2026-1"), ("S2", "2026-1")]

    run_db(body)


def test_two_line_header_mapping_fixed_by_hand_is_reused(run_db) -> None:
    """WO-M2 (2): names the system does not know, mapped by hand once, apply to the same layout again; one other
    column name makes it another layout."""

    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1")
        rows = [["S1", "가", 4000000, None, 4100000, None]]
        content = honam_book(rows, amount="수업료A")
        a = await analyze(session, tenant, "tuition", content)
        assert a.missing_columns
        mapping = {"billed_amount": 2, "billed_amount__to": 4}
        a = await analyze(session, tenant, "tuition", content, mapping=mapping)
        assert a.blockers == [] and len(a.rows) == 2
        await up.commit(session, tenant, a, uploader="담당자")

        again = await analyze(session, tenant, "tuition", content)
        assert again.profile_applied and again.blockers == []
        assert [r.values["billed_amount"] for r in again.rows] == [4000000, 4100000]
        other = await analyze(session, tenant, "tuition", honam_book([r[:] for r in rows], amount="수업료B"))
        assert not other.profile_applied

    run_db(body)


def test_tc21_mapping_fixed_by_hand_is_reused(run_db) -> None:
    """TC-21 / X-01: the mapping confirmed for a header shape applies to the next file with that shape."""

    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1")
        content = book(["ID", "기간", "금액(원)"], [["S1", "2025년도 2학기", 4000000]])
        a = await analyze(session, tenant, "tuition", content)
        assert set(a.missing_columns) == {"학번", "학기", "등록금 고지액"}
        info = up.analysis_body(a)
        assert not info["can_confirm"] and [c["header"] for c in info["mapping"]["columns"]] == ["ID", "기간", "금액(원)"]

        mapping = {"student_no": 0, "semester": 1, "billed_amount": 2}
        a = await analyze(session, tenant, "tuition", content, mapping=mapping)
        assert a.blockers == [] and not a.profile_applied
        await up.commit(session, tenant, a, uploader="담당자")
        assert await count(session, UploadMappingProfile, UploadMappingProfile.tenant_id == tenant.id) == 1

        again = await analyze(session, tenant, "tuition", book(["ID", "기간", "금액(원)"],
                                                               [["S1", "2026년도 1학기", 4100000]]))
        assert again.profile_applied and again.missing_columns == [] and again.rows[0].values["billed_amount"] == 4100000

        with pytest.raises(ValueError, match="알 수 없는 열"):
            await analyze(session, tenant, "tuition", content, mapping={"nope": 0})

    run_db(body)


def test_api(run_db) -> None:
    import httpx

    from api.deps import get_current_tenant_id, require_active
    from database import get_db
    from main import app

    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S1")

        async def db():
            yield session

        app.dependency_overrides[get_db] = db
        app.dependency_overrides[get_current_tenant_id] = lambda: tenant.id
        app.dependency_overrides[require_active] = lambda: SimpleNamespace(id=None, tenant_id=tenant.id)
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
                forms = (await client.get("/uploads/forms")).json()
                assert [f["code"] for f in forms] == ["1", "2", "4", "5", "6", "7", "8", "9"]
                tuition = next(f for f in forms if f["slug"] == "tuition")
                assert tuition["amount_basis"] and {c["of"] for c in tuition["wide_columns"]} >= {"semester"}

                template = await client.get("/uploads/tuition/template")
                assert template.status_code == 200 and template.content[:2] == b"PK"
                assert (await client.get("/uploads/visa/template")).status_code == 404

                file = {"file": ("등록금.xlsx", book(["학번", "학기", "등록금 고지액", "납부일자", "환불여부", "납부방식"],
                                                     [["S1", "2025년도 2학기", 4000000, "2025-08-25", "N", "완납"]]))}
                checked = (await client.post("/uploads/tuition/validate", files=file,
                                             data={"aggregate": '{"b": 1}'})).json()
                assert (checked["valid"], checked["can_confirm"], checked["rows"][0]["result"]) == (1, True, "정상")
                assert checked["aggregate"]["differences"] == 0

                bad = await client.post("/uploads/tuition/validate", files=file, data={"options": "[1]"})
                assert bad.status_code == 400

                done = await client.post("/uploads/tuition/commit", files=file, data={"uploader": "담당자"})
                assert done.status_code == 200, done.text
                assert done.json()["replaced"] == {"insert": 1, "update": 0, "delete": 0}

                blocked = await client.post("/uploads/tuition/commit", files={
                    "file": ("x.xlsx", book(["학번", "학기", "등록금 고지액"], [["S9", "2025년도 2학기", 1]]))})
                assert blocked.status_code == 422

                history = (await client.get("/uploads/history")).json()
                assert history[0]["type"] == "등록금·장학금 내역" and history[0]["total"] == "1행"
        finally:
            app.dependency_overrides.clear()

    run_db(body)
