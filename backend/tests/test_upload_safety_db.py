"""Upload safeguards, 묶음 A of WO revision 3 (decision #128): the replace notice and its warnings (WO-U1), the
same-content warning (WO-U2), Korean time on screen (WO-U3) and the history status (WO-U4).
Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select

from api.services import ieqas_upload as up
from api.timefmt import kst_text
from models import TuitionRecord
from models.operations import UploadBatch
from tests.test_ieqas_recalc_db import make_school
from tests.test_ieqas_screens_db import api
from tests.test_ieqas_upload_db import add_students, analyze, book

pytestmark = pytest.mark.db

ILLEGAL_HEADERS = ["학번", "성명", "확인일", "담당자"]
NOS = [f"S{i:02d}" for i in range(10)]


def illegal_rows(nos) -> list[list]:
    return [[no, f"학생{no}", date(2025, 11, 3), "국제교류팀"] for no in nos]


def test_kst_text() -> None:
    assert kst_text(datetime(2026, 12, 22, 15, 30, tzinfo=timezone.utc)) == "2026.12.23 00:30"
    assert kst_text(datetime(2026, 12, 22, 15, 30)) == "2026.12.23 00:30"  # naive = UTC (the old rows)
    assert kst_text(None) == "-"


def test_replace_notice_and_drop_warning(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, *NOS)
        first = await analyze(session, tenant, "illegal-stay", book(ILLEGAL_HEADERS, illegal_rows(NOS)))
        assert first.replace["summary"] == "새 파일 10행이 반영됩니다 (지금은 이 양식의 자료가 없습니다)"
        assert not first.replace["needs_ack"]
        await up.commit(session, tenant, first, uploader="담당자")

        fewer = await analyze(session, tenant, "illegal-stay", book(ILLEGAL_HEADERS, illegal_rows(NOS[:8])))
        assert fewer.replace["summary"] == "기존 10행이 지워지고 새 파일 8행으로 바뀝니다"
        assert not fewer.replace["needs_ack"]  # 20%: no warning

        partial = await analyze(session, tenant, "illegal-stay", book(ILLEGAL_HEADERS, illegal_rows(NOS[:7])))
        assert partial.replace["warnings"] == ["행 수가 30% 줄어듭니다 (10 → 7). 일부만 담긴 파일이 아닌지 확인하세요"]
        with pytest.raises(up.NeedsAcknowledgement):
            await up.commit(session, tenant, partial, uploader="담당자")
        await up.commit(session, tenant, partial, uploader="담당자", acknowledged=True)
        batch = await session.scalar(select(UploadBatch).where(UploadBatch.tenant_id == tenant.id)
                                     .order_by(UploadBatch.uploaded_at.desc()).limit(1))
        assert batch.meta["acknowledged"] == partial.replace["warnings"]  # kept with the upload (and its audit row)

    run_db(body)


def test_language_notice_counts_scores_and_claims_on_both_sides(run_db) -> None:
    headers = ["학번", "성명", "구분", "언어능력시험", "성적취득일자", "소명코드"]
    rows = [[no, f"학생{no}", "재학", "TOPIK 2급", date(2025, 5, 1), "③"] for no in NOS]

    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, *NOS)
        first = await analyze(session, tenant, "topik", book(headers, rows))
        assert first.replace["summary"].startswith("새 파일 10행이 반영됩니다")
        await up.commit(session, tenant, first, uploader="담당자")

        again = await analyze(session, tenant, "topik", book(headers, rows))
        assert again.replace["summary"] == ("기존 언어성적 10건·소명 10건이 지워지고 "
                                            "새 파일의 언어성적 10건·소명 10건으로 바뀝니다")
        assert len(again.replace["warnings"]) == 1 and again.replace["same_as"]  # no false "줄어듭니다"

    run_db(body)


def test_same_content_warning(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, *NOS)
        await up.commit(session, tenant, await analyze(
            session, tenant, "illegal-stay", book(ILLEGAL_HEADERS, illegal_rows(NOS[:3]))), uploader="김담당")

        # the same rows in another order (a file saved again): same content
        again = await analyze(session, tenant, "illegal-stay", book(ILLEGAL_HEADERS, illegal_rows(NOS[2::-1])))
        assert again.replace["same_as"]["uploader"] == "김담당"
        assert again.replace["needs_ack"] and again.replace["warnings"][0].startswith("이미 반영된 파일과 내용이 같습니다")

        changed = await analyze(session, tenant, "illegal-stay", book(ILLEGAL_HEADERS, illegal_rows(NOS[1:4])))
        assert changed.replace["same_as"] is None and not changed.replace["needs_ack"]

        # only the upload applied now counts: after another file replaced it, the first file is new again
        await up.commit(session, tenant, changed, uploader="김담당")
        first_again = await analyze(session, tenant, "illegal-stay", book(ILLEGAL_HEADERS, illegal_rows(NOS[:3])))
        assert first_again.replace["same_as"] is None

    run_db(body)


def test_confirm_route_history_status_and_kst(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, *NOS)
        content = book(ILLEGAL_HEADERS, illegal_rows(NOS[:4]))
        async with api(session, tenant) as client:
            files = {"file": ("(5) 불법체류 확인.xlsx", content)}
            checked = (await client.post("/uploads/illegal-stay/validate", files=files)).json()
            assert checked["replace"]["summary"] == "새 파일 4행이 반영됩니다 (지금은 이 양식의 자료가 없습니다)"
            assert "content_hash" not in checked["replace"]
            assert (await client.post("/uploads/illegal-stay/commit", files=files)).status_code == 200

            same = await client.post("/uploads/illegal-stay/commit", files=files)
            assert same.status_code == 409 and "이미 반영된 파일과 내용이 같습니다" in same.json()["detail"]
            again = await client.post("/uploads/illegal-stay/commit", files=files, data={"acknowledged": "true"})
            assert again.status_code == 200, again.text

            history = (await client.get("/uploads/history")).json()
        assert [h["status"] for h in history] == ["현재 적용 중", "대체됨"]
        assert [h["file"] for h in history] == ["(5) 불법체류 확인.xlsx"] * 2
        batches = (await session.scalars(select(UploadBatch).where(UploadBatch.tenant_id == tenant.id)
                                         .order_by(UploadBatch.uploaded_at.desc()))).all()
        assert history[0]["datetime"] == kst_text(batches[0].uploaded_at)
        assert again.json()["datetime"] == history[0]["datetime"]

    run_db(body)


def test_uploading_a_form_again_warns_about_typed_reasons(run_db) -> None:
    headers = ["학번", "성명", "학기", "등록금 고지액", "납부일자", "납부방식", "환불여부", "비고"]

    def rows(note):
        return [["S00", "학생S00", "2025년도 2학기", 4_000_000, date(2025, 12, 1), "완납", "N", note]]

    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, "S00")
        first = await analyze(session, tenant, "tuition", book(headers, rows("소명자: 기준일 이후 납부 (10.14 완납)")))
        assert not first.replace["needs_ack"], first.replace
        await up.commit(session, tenant, first, uploader="담당자")
        rec = await session.scalar(select(TuitionRecord).where(TuitionRecord.tenant_id == tenant.id))
        assert (rec.is_claim, rec.claim_reason, rec.claim_memo) == (True, 1, "10.14 완납")
        again = await analyze(session, tenant, "tuition", book(headers, rows("소명자")))
        assert any("소명 사유·메모 1건" in w for w in again.replace["warnings"])

    run_db(body)


def test_comparison_of_the_current_upload_and_the_new_file(run_db) -> None:
    """Wireframe 14: file name, students and the students form (1) would delete."""
    headers = ["학번", "성명", "과정구분", "입학구분", "입학유형", "입학학기", "학적상태"]

    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, *NOS)
        first = await analyze(session, tenant, "illegal-stay", book(ILLEGAL_HEADERS, illegal_rows(NOS[:4])))
        assert first.replace["current"] is None and first.replace["students"] == (0, 4)
        await up.commit(session, tenant, first, uploader="담당자")
        again = await analyze(session, tenant, "illegal-stay", book(ILLEGAL_HEADERS, illegal_rows(NOS[:3])))
        assert again.replace["current"]["file_name"] == again.replace["file_name"] == "upload.xlsx"
        assert again.replace["students"] == (4, 3)

        rows = [[no, f"학생{no}", "학부", "신입", "1.한국어트랙-비예체능계열", "2025년도 2학기", "재학"] for no in NOS[:8]]
        students = await analyze(session, tenant, "student-info", book(headers, rows))
        assert students.replace["students"] == (10, 8)
        assert students.replace["deleted_students"] == [{"student_no": no, "name": f"학생{no}"} for no in NOS[8:]]

        programs = await analyze(session, tenant, "law-session", book(
            ["프로그램ID", "교육주제", "교육일자", "교육시간", "필수주제 포함"], [["P1", "법령", date(2025, 5, 14), 60, "Y"]]))
        assert programs.replace["students"] is None  # 운영현황 has no 학번

    run_db(body)


def test_a_paid_amount_header_must_be_confirmed(run_db) -> None:
    """WO-V8: '납입액' does not say whether it is before 감면, so 확정 waits for the answer."""
    def file(header):
        return book(["학번", "성명", "학기", header, "납부일자", "환불여부"],
                    [["S00", "학생S00", "2025년도 2학기", 4_000_000, date(2025, 8, 25), "N"]])

    async def body(session):
        tenant = await make_school(session)
        await add_students(session, tenant, *NOS)
        a = await analyze(session, tenant, "tuition", file("등록금납입액"))
        assert a.amount_check == {"header": "등록금납입액", "confirmed": False}
        assert a.blockers == ['파일의 "등록금납입액" 열이 감면 전 금액인지 확인이 필요합니다']
        with pytest.raises(up.ConfirmBlocked):
            await up.commit(session, tenant, a, uploader="담당자", acknowledged=True)

        # an answer for another header does not count
        other = await analyze(session, tenant, "tuition", file("등록금 납부액"), mapping={"billed_amount": 3},
                              options={"amount_confirmed": "등록금납입액"})
        assert other.amount_check == {"header": "등록금 납부액", "confirmed": False}

        yes = await analyze(session, tenant, "tuition", file("등록금납입액"),
                            options={"amount_basis": "billed", "amount_confirmed": "등록금납입액"})
        assert yes.rows[0].parsed.warnings == []  # asked once for the file, not on every row
        assert yes.blockers == [] and yes.rows[0].values["billed_amount"] == 4_000_000
        assert up.content_hash(yes) == up.content_hash(a)  # the answer is not part of the file's content
        await up.commit(session, tenant, yes, uploader="담당자")
        batch = await session.scalar(select(UploadBatch).where(UploadBatch.tenant_id == tenant.id))
        assert batch.meta["amount_check"] == {"header": "등록금납입액", "confirmed": True}

        # 납부액 is an answer too: the amounts load as 납부액 and the indicator stays 확정 불가
        paid = await analyze(session, tenant, "tuition", file("등록금납입액"), options={"amount_basis": "paid"})
        assert paid.amount_check is None and paid.rows[0].values["billed_amount"] is None

        clear = await analyze(session, tenant, "tuition", file("등록금 고지액"))
        assert clear.amount_check is None and clear.blockers == []

    run_db(body)
