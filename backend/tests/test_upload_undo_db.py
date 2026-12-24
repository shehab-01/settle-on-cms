"""직전 업로드 되돌리기 (WO-U5; the CEO's answer 6 of 2026-12-24): api/services/ieqas_undo.py.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import uuid
from datetime import date

import pytest
from sqlalchemy import func, select

from api.services import ieqas_claims as claims
from api.services import ieqas_supplement as supplement
from api.services import ieqas_undo as undo
from api.services import ieqas_upload as up
from api.services.years import switch_year
from ieqas.domain import Indicator
from models import (
    AuditLog,
    DomesticTuitionInput,
    ExemptionRecord,
    IndicatorResult,
    Student,
    SupplementInput,
    TuitionRecord,
    UploadBatch,
    UploadUndo,
    VisaRecord,
)
from tests.test_eval_year_db import YEAR_MODELS
from tests.test_ieqas_recalc_db import make_school
from tests.test_ieqas_screens_db import api
from tests.test_ieqas_upload_db import STUDENT_HEADERS, book, student_row

pytestmark = pytest.mark.db

NOT_DATA = {"upload_batches", "upload_undos", "indicator_results", "verdict_results"}
SLUGS = {"1": "student-info", "2": "topik", "4": "attendance", "5": "illegal-stay", "6": "tuition",
         "7": "law-education", "8": "dropout", "9": "law-session"}
FEE = ["학번", "학기", "등록금 고지액", "납부일자", "납부방식", "환불여부", "비고"]
LAW = ["프로그램ID", "교육주제", "교육일자", "교육시간(분)", "필수주제 포함"]


async def put(session, tenant, form, headers, *rows):
    a = await up.analyze(session, tenant, up.official_form(SLUGS[form]), book(headers, list(rows)), f"{form}.xlsx")
    assert not a.blockers, (a.blockers, [r.parsed.errors for r in a.rows])
    await up.commit(session, tenant, a, uploader="담당자", acknowledged=True)
    return a


def fee(no, note=None, *, method="완납", billed=4_000_000, refunded="N", term="2025년도 2학기"):
    return [no, term, billed, "2025-08-25", method, refunded, note]


async def everything(session, tenant) -> dict:
    """Every form row and 소명 of the school, with ids and times, and the calculated values."""
    out = {}
    for t in [m.__table__ for m in YEAR_MODELS] + [VisaRecord.__table__]:
        if t.name not in NOT_DATA:
            out[t.name] = sorted(map(repr, (await session.execute(select(t).where(
                t.c.tenant_id == tenant.id))).mappings()))
    out["values"] = sorted(map(repr, (await session.execute(select(
        IndicatorResult.indicator_code, IndicatorResult.applicant_type, IndicatorResult.stage,
        IndicatorResult.calculated_value, IndicatorResult.judgment).where(
        IndicatorResult.tenant_id == tenant.id))).tuples()))
    return out


async def undo_last(session, tenant) -> dict:
    seen = await undo.preview(session, tenant)
    done = await undo.undo(session, tenant, uuid.UUID(seen["batch_id"]))
    assert {k: done[k] for k in seen} == seen  # what the window said is what happened
    assert done["ieqas"]["ok"]
    return seen


async def full_school(session):
    """Every form uploaded once, with 소명 and 보완 입력 typed on it."""
    tenant = await make_school(session)
    session.add_all(DomesticTuitionInput(tenant_id=tenant.id, semester=s, student_count=10, tuition_total=30_000_000,
                                         scholarship_total=0) for s in ("2025-2", "2026-1"))
    await put(session, tenant, "1", STUDENT_HEADERS, *(student_row(f"A{i}") for i in range(4)),
              [*student_row("D1")[:-1], "재학"])
    await put(session, tenant, "9", LAW, ["P1", "법령", "2025-05-01", 60, "Y"])
    await put(session, tenant, "7", ["학번", "프로그램ID", "이수여부"], *([f"A{i}", "P1", "Y"] for i in range(3)))
    await put(session, tenant, "2", ["학번", "구분", "언어능력시험", "성적취득일자", "비고(소명자)"], ["A0", "신입", "TOPIK 4급", "2025-05-01", None],
              ["A1", "신입", None, None, "③"])
    await put(session, tenant, "4", ["학번", "출석률(%)"], ["A0", 95], ["A1", 80])
    await put(session, tenant, "5", ["학번", "확인일"], ["A3", "2025-11-03"])
    await put(session, tenant, "8", ["학번", "소명내용"], ["X9", 2])
    await put(session, tenant, "6", FEE, fee("A0"), fee("A1", method=None), fee("A2", "소명자: 복학자"))
    session.add_all(VisaRecord(tenant_id=tenant.id, student_no=no, expiry_date=date(2027, 1, 1)) for no in ("A0", "A1"))
    await typed(session, tenant, "payment_method", "분할", "A1")
    await claims.save_rows(session, tenant, Indicator.TUITION, [claims.RowClaim("A0", "2025-2", 1, "처음 메모")])
    await up.recalculate_quietly(session, tenant.id)
    return tenant


async def typed(session, tenant, name, value, no):
    await supplement.apply(session, tenant, [{"source": "6", "field": name, "value": value, "student_no": no,
                                              "semester": "2025-2"}])


SECOND = {  # another file for every form: rows changed, dropped and added
    "1": (STUDENT_HEADERS, [student_row("A0", "새이름"), student_row("A1"), student_row("N1")]),
    "2": (["학번", "구분", "언어능력시험", "성적취득일자", "비고(소명자)"], [["A1", "신입", "TOPIK 3급", "2025-06-01", None], ["A2", "신입", None, None, "⑥"]]),
    "4": (["학번", "출석률(%)"], [["A2", 70]]),
    "5": (["학번", "확인일"], [["A2", "2025-12-03"]]),
    "6": (FEE, [fee("A0", billed=1), fee("A3", "소명자")]),
    "7": (["학번", "프로그램ID", "이수여부"], [["A3", "P1", "Y"]]),
    "8": (["학번", "소명내용"], [["A2", 1]]),
    "9": (LAW, [["P1", "바뀐 법령", "2025-06-01", 30, "N"], ["P2", "새 교육", "2025-06-02", 60, "Y"]]),
}


@pytest.mark.parametrize("form", sorted(SECOND))
def test_undo_brings_back_everything_the_file_replaced(run_db, form) -> None:
    async def body(session):
        tenant = await full_school(session)
        before = await everything(session, tenant)
        await put(session, tenant, form, SECOND[form][0], *SECOND[form][1])
        assert await everything(session, tenant) != before
        seen = await undo_last(session, tenant)
        after = await everything(session, tenant)
        for name in before:
            assert after[name] == before[name], name
        assert seen["previous"]["file_name"] == f"{form}.xlsx" and seen["hidden"]["student_nos"] == []
        if form == "1":  # A2, A3 and D1 had been dropped, with a 이수, a 등록금 and a 불법체류 row
            assert (seen["students_out"], seen["students_back"]) == (1, 3) and "기록 3건 포함" in " ".join(seen["lines"])
        with pytest.raises(undo.UndoError):  # one step only
            await undo.preview(session, tenant)

    run_db(body)


def test_what_was_typed_after_the_file_stays(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        await put(session, tenant, "6", FEE, fee("A0", billed=1), fee("A1", method=None, billed=1), fee("A2", billed=1))
        await typed(session, tenant, "payment_method", "일부", "A1")
        await claims.save_rows(session, tenant, Indicator.TUITION, [claims.RowClaim("A1", "2025-2", 2, "나중 메모")])
        seen = await undo_last(session, tenant)
        assert seen["kept"] == {"claims": 1, "supplements": 1} and seen["hidden"]["claims"] == 0
        rows = {r.student_no: r for r in await session.scalars(select(TuitionRecord).where(
            TuitionRecord.tenant_id == tenant.id))}
        assert {r.billed_amount for r in rows.values()} == {4_000_000}  # the file's data went back
        assert (rows["A1"].payment_method, rows["A1"].is_claim, rows["A1"].claim_memo) == ("일부", True, "나중 메모")
        assert (rows["A0"].is_claim, rows["A0"].claim_memo) == (True, "처음 메모")  # typed before the file
        assert rows["A2"].is_claim and rows["A2"].claim_reason == 3 or rows["A2"].claim_memo is None

    run_db(body)


def test_language_claims_typed_after_the_file_stay(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        await put(session, tenant, "2", ["학번", "구분", "비고(소명자)"], ["A1", "신입", "⑥"], ["A3", "신입", "⑥"])
        edit = [claims.ClaimEdit("A1", 6), claims.ClaimEdit("A2", 5, completed_on=date(2025, 1, 1)),
                claims.ClaimEdit("A3", 8)]  # A1 as the file has it, A2 new, A3 changed
        await claims.save(session, tenant, Indicator.LANG_NEW, edit)
        seen = await undo_last(session, tenant)
        got = {r.student_no: (r.code, r.completed_on) for r in await session.scalars(select(ExemptionRecord).where(
            ExemptionRecord.tenant_id == tenant.id, ExemptionRecord.indicator == "lang_new"))}
        assert got == {"A1": (3, None), "A2": (5, date(2025, 1, 1)), "A3": (8, None)} and seen["kept"]["claims"] == 2

    run_db(body)


def test_first_upload_undone_hides_entries_and_the_next_file_uses_them(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await put(session, tenant, "1", STUDENT_HEADERS, *(student_row(f"A{i}") for i in range(4)))
        await put(session, tenant, "6", FEE, *(fee(f"A{i}", method=None) for i in range(3)))
        await typed(session, tenant, "payment_method", "분할", "A0")
        await typed(session, tenant, "payment_method", "일부", "A1")
        await claims.save_rows(session, tenant, Indicator.TUITION,
                               [claims.RowClaim("A1", "2025-2", 2, "메모"), claims.RowClaim("A2", "2025-2", 1)])
        seen = await undo_last(session, tenant)
        assert "지워집니다" in seen["summary"] and seen["previous"] is None
        assert seen["hidden"] == {"claims": 2, "supplements": 2, "student_nos": ["A0", "A1", "A2"]}
        assert await session.scalar(select(func.count()).select_from(TuitionRecord).where(
            TuitionRecord.tenant_id == tenant.id)) == 0
        shown = await supplement.missing(session, tenant)
        assert [(h["student_no"], h["value"], h["label"]) for h in shown["hidden"]] == [
            ("A0", "분할", "납부방식"), ("A1", "일부", "납부방식")]
        assert shown["count"] == 0 and shown["optional"] == []
        assert [(h["student_no"], h["memo"]) for h in await undo.hidden_claims(session, tenant, "tuition")] == [
            ("A1", "메모"), ("A2", None)]

        # the right file: A0 blank (typed value used), A1 has its own 납부방식 and no 소명, A2 brings its own 소명
        a = await put(session, tenant, "6", FEE, fee("A0", method=None), fee("A1"), fee("A2", "소명자: 복학자"))
        assert a.replace["revived"] == 2 and "2건이 다시 쓰입니다" in " ".join(a.replace["notices"])
        assert not any("보완 입력값" in w for w in a.replace["warnings"])
        rows = {r.student_no: (r.payment_method, r.is_claim, r.claim_reason, r.claim_memo)
                for r in await session.scalars(select(TuitionRecord).where(TuitionRecord.tenant_id == tenant.id))}
        assert rows["A0"] == ("분할", False, None, None) and rows["A1"] == ("완납", True, 2, "메모")
        assert rows["A2"][1] and rows["A2"][3] is None and rows["A2"][2] != 1
        assert await undo.hidden_claims(session, tenant, "tuition") == []
        assert (await supplement.missing(session, tenant))["hidden"] == []
        # and undone once more, they are kept once more
        assert (await undo_last(session, tenant))["hidden"]["claims"] == 1
        assert {(t.student_no, t.field) for t in await session.scalars(select(SupplementInput).where(
            SupplementInput.tenant_id == tenant.id, SupplementInput.hidden))} == {("A0", "payment_method"), ("A1", "claim")}

    run_db(body)


def test_claims_of_a_student_off_the_roster_are_not_the_target(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        start = await everything(session, tenant)
        await put(session, tenant, "1", STUDENT_HEADERS, *(student_row(f"A{i}") for i in range(4)), student_row("D1"),
                  [*student_row("N1")[:-1], "재학"], student_row("X9"))  # N1 is new; X9 had a 소명 without being listed
        await claims.save(session, tenant, Indicator.LANG_NEW, [claims.ClaimEdit("A1", 3), claims.ClaimEdit("N1", 6)])
        await claims.save(session, tenant, Indicator.DROPOUT, [claims.ClaimEdit("X9", 2), claims.ClaimEdit("N1", 1)])
        seen = await undo_last(session, tenant)
        assert seen["hidden"] == {"claims": 2, "supplements": 0, "student_nos": ["N1"]} and seen["students_out"] == 2

        now = await everything(session, tenant)
        assert now["values"] == start["values"]  # hidden: not calculated
        for key in ("lang_new", "dropout"):
            view = await claims.view(session, tenant, key)
            assert "N1" not in {r["student_no"] for r in view["rows"]}
            assert [h["student_no"] for h in view["hidden"]] == ["N1"]
            assert not any("대상 명단에 없는" in w for w in view["after"]["warnings"])
        assert "X9" in {r["student_no"] for r in (await claims.view(session, tenant, "dropout"))["rows"]}  # as before
        # saving the screen or a new 소명 file leaves the hidden ones alone
        await claims.save(session, tenant, Indicator.LANG_NEW, [])
        await put(session, tenant, "8", ["학번", "소명내용"], ["X9", 2])
        assert await session.scalar(select(func.count()).select_from(ExemptionRecord).where(
            ExemptionRecord.tenant_id == tenant.id, ExemptionRecord.status == "hidden")) == 2
        # the student comes back
        a = await put(session, tenant, "1", STUDENT_HEADERS, *(student_row(f"A{i}") for i in range(4)), student_row("N1"))
        assert a.replace["revived"] == 2
        view = await claims.view(session, tenant, "lang_new")
        assert next(r["claim_status"] for r in view["rows"] if r["student_no"] == "N1") == "counted"
        assert view["hidden"] == []

    run_db(body)


def test_visa_file_goes_back_for_its_students_only(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        before = await everything(session, tenant)
        async with api(session, tenant) as client:
            content = book(["학번", "이름", "비자유형", "체류만료일"],
                           [["A1", "학생", "D-2", "2028-02-02"], ["A2", "학생", "D-2", "2028-03-03"]])
            res = await client.post("/uploads/visa/commit", files={"file": ("3.xlsx", content)})
            assert res.status_code == 200, res.text
            assert await everything(session, tenant) != before
            a0 = await session.scalar(select(VisaRecord).where(VisaRecord.tenant_id == tenant.id,
                                                               VisaRecord.student_no == "A0"))
            a0.expiry_date = date(2029, 9, 9)  # another student, changed since
            await session.flush()
            seen = (await client.get("/uploads/undo")).json()
            assert (seen["form"], seen["now"], seen["back"]) == ("3", 2, 1)
            assert (await client.post("/uploads/undo", json={"batch_id": seen["batch_id"]})).status_code == 200
        got = {r.student_no: r.expiry_date for r in await session.scalars(select(VisaRecord).where(
            VisaRecord.tenant_id == tenant.id))}
        assert got == {"A0": date(2029, 9, 9), "A1": date(2027, 1, 1)}

    run_db(body)


def test_api_only_the_last_upload_of_the_year(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        async with api(session, tenant) as client:
            assert (await client.get("/uploads/undo")).status_code == 409
            for names in (["A1", "A2"], ["A1"], ["A1", "A2", "A3"]):
                await put(session, tenant, "1", STUDENT_HEADERS, *map(student_row, names))
            hist = (await client.get("/uploads/history")).json()
            assert [(h["status"], h["can_undo"]) for h in hist] == [("현재 적용 중", True), ("대체됨", False), ("대체됨", False)]
            first = await session.scalar(select(UploadBatch.id).where(UploadBatch.tenant_id == tenant.id).order_by(
                UploadBatch.uploaded_at).limit(1))
            assert (await client.post("/uploads/undo", json={"batch_id": str(first)})).status_code == 409
            seen = (await client.get("/uploads/undo")).json()
            assert (seen["now"], seen["back"], seen["students_out"]) == (3, 1, 2)
            assert (await client.post("/uploads/undo", json={"batch_id": seen["batch_id"]})).status_code == 200
            hist = (await client.get("/uploads/history")).json()
            assert [(h["status"], h["can_undo"]) for h in hist] == [("취소됨", False), ("현재 적용 중", False), ("대체됨", False)]
            assert (await client.post("/uploads/undo", json={"batch_id": seen["batch_id"]})).status_code == 409
        # the same file again is not "already applied"; the one in use is
        same = await up.analyze(session, tenant, up.official_form("student-info"), book(STUDENT_HEADERS, [
            student_row(n) for n in ("A1", "A2", "A3")]), "x.xlsx")
        again = await up.analyze(session, tenant, up.official_form("student-info"), book(STUDENT_HEADERS, [
            student_row("A1")]), "x.xlsx")
        assert same.replace["same_as"] is None and again.replace["same_as"]
        assert await session.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.tenant_id == tenant.id, AuditLog.action == "UPLOAD_UNDO")) == 1

    run_db(body)


def test_each_year_has_its_own_undo(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await put(session, tenant, "1", STUDENT_HEADERS, student_row("A1"))
        await switch_year(session, tenant, 2027)
        with pytest.raises(undo.UndoError):
            await undo.preview(session, tenant)
        await put(session, tenant, "1", STUDENT_HEADERS, student_row("B1"), student_row("B2"))
        await undo_last(session, tenant)
        assert await session.scalar(select(func.count()).select_from(Student).where(Student.tenant_id == tenant.id)) == 0
        await switch_year(session, tenant, 2026)
        assert await session.scalar(select(Student.student_no).where(Student.tenant_id == tenant.id)) == "A1"
        assert (await undo.preview(session, tenant))["now"] == 1
        assert await session.scalar(select(func.count()).select_from(UploadUndo).where(
            UploadUndo.tenant_id == tenant.id)) == 1

    run_db(body)


def test_a_year_without_rules_is_refused(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        async with api(session, tenant) as client:
            res = await client.put("/tenant/config", json={"eval_year": 2031})
            assert res.status_code == 422 and "2031 평가연도의 판정 기준" in res.text
            assert tenant.eval_year == 2026

    run_db(body)
