"""연도별 종합 판정 이력 (WO-Y11) and 지난 연도 결과 입력 (WO-R8)."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import select

from api.services import closing, past_results
from ieqas.qualitative import CODES
from models import QualitativeText
from models.foundation import AuditLog
from tests.test_year_closing_db import closable
from tests.test_year_draft_db import NEXT, START
from tests.test_year_view_db import PAST, STUDENT_HEADERS, client_of, full_school, student_row, upload

pytestmark = pytest.mark.db
HEADERS = ["지표", "평가연도", "구분", "산출값", "통과여부", "신청트랙", "판정"]
SAMPLE = Path(__file__).resolve().parents[2] / "frontend/public/templates/sample-indicator-history.xlsx"


def book(rows: list[list], headers=HEADERS, percent: bool = False) -> bytes:
    wb = Workbook()
    wb.active.append(headers)
    for r in rows:
        wb.active.append(r)
    if percent:
        for row in wb.active.iter_rows(min_row=2, min_col=4, max_col=4):
            row[0].number_format = "0.00%"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


async def send(client, *files: bytes, headers=None):
    return await client.post("/indicators/history/import", headers=headers,
                             files=[("file", (f"f{i}.xlsx", f)) for i, f in enumerate(files, start=1)])


async def history(client, headers=None) -> dict[int, dict]:
    return {r["year"]: r for r in (await client.get("/indicators/history/verdicts", headers=headers)).json()}


def test_several_files_and_what_is_missing(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            fees = book([["등록금 부담률", 2024, None, 86.5, "통과", "실태조사", "정상"],
                         ["법령 이수율", 2024, None, 61, "통과", None, None]])
            rest = book([["중도탈락률", 2024, None, 0.052, "통과", None, None]], percent=True)
            r = (await send(client, fees, rest)).json()
            assert (r["imported"], r["errors"]) == (3, [])
            assert r["years"] == [{"year": 2024, "entered": 3, "of": 5,
                                   "missing": ["언어능력(신입)", "언어능력(재학)", "불법체류율"]}]

            # 언어능력 counts when both its values are there; the track and 판정 typed before stay
            r = (await send(client, book([["공인언어능력", 2024, "신입", 40, None, None, None]]))).json()
            assert (r["years"][0]["entered"], r["years"][0]["missing"]) == (3, ["언어능력(재학)", "불법체류율"])
            r = (await send(client, book([["공인언어능력", 2024, "재학", 41, None, None, None]]))).json()
            assert (r["years"][0]["entered"], r["years"][0]["missing"]) == (4, ["불법체류율"])

            rows = await history(client)
            assert list(rows) == [2026, 2024]
            assert rows[2024] == {
                "year": 2024, "track": "survey", "verdict": "정상", "tone": "green", "core": None, "state": "results",
                "closed": False, "values": [
                    {"label": "등록금 부담률", "value": 86.5, "passed": True},
                    {"label": "법령 이수율", "value": 61.0, "passed": True},
                    {"label": "중도탈락률", "value": 5.2, "passed": True},
                    {"label": "언어능력(신입)", "value": 40.0, "passed": None},
                    {"label": "언어능력(재학)", "value": 41.0, "passed": None}]}
            now = rows[2026]
            assert (now["track"], now["state"], now["closed"], now["values"]) == ("monitoring", "current", False, [])
            assert now["core"].endswith(" / 4") and now["verdict"]

            [old] = [y for y in (await client.get("/indicators/history/years")).json() if y["year"] == "2024"]
            assert (old["title"], old["badge_label"]) == ("실태조사 · 정상", "결과만 입력됨")
            assert old["sub"].startswith("등록금 부담률 86.5% 충족 · ")
            trend = (await client.get("/indicators/trends")).json()["DROPOUT_RATE"]
            assert trend[0] == {"label": "2024", "value": 5.2, "passed": True}
        log = await session.scalar(select(AuditLog).where(AuditLog.tenant_id == tenant.id,
                                                          AuditLog.action == "HISTORY_IMPORT").limit(1))
        assert log.meta["years"] == [2024]
    run_db(body)


def test_rows_that_are_left_out(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            rows = [["중도탈락률", 2024, None, 5, None, "모니터링", None],
                    ["없는지표", 2024, None, 5, None, None, None],
                    ["중도탈락률", "작년", None, 5, None, None, None],
                    ["중도탈락률", 2023, None, "x", None, None, None],
                    ["중도탈락률", 2023, None, 850, None, None, None],
                    ["공인언어능력", 2023, None, 40, None, None, None],
                    ["중도탈락률", 2026, None, 5, None, None, None],
                    ["중도탈락률", 2024, None, 6, None, None, None],
                    ["등록금부담률", 2024, None, 80, None, "실태조사", None],
                    ["등록금부담률", 2024, None, 80, None, None, "합격"]]
            r = (await send(client, book(rows))).json()
            assert r["imported"] == 1
            said = {e["row"]: e["message"] for e in r["errors"]}
            assert list(said) == list(range(3, 12))
            for n, text in ((3, "알 수 없는 지표"), (4, "평가연도 오류"), (5, "산출값 오류"), (6, "0~100"), (7, "신입/재학"),
                            (8, "과거 연도만"), (9, "값이 앞의 행과"), (10, "신청트랙이 앞의 행과"), (11, "판정(충족·미충족")):
                assert text in said[n], said[n]

            # one unreadable file: nothing is saved
            good = book([["중도탈락률", 2022, None, 5, None, None, None]])
            r = await send(client, good, b"not excel")
            assert r.status_code == 400 and r.json()["detail"].startswith("f2.xlsx: ")
            r = await send(client, book([["중도탈락률", 5]], headers=["지표", "산출값"]))
            assert r.status_code == 400 and "평가연도" in r.json()["detail"]
            assert 2022 not in await history(client)
    run_db(body)


def test_a_year_with_its_own_data(run_db) -> None:
    """Opened: listed as 지난 연도 입력 중 with its typed values; with students it is calculated and typing is refused."""
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            typed = book([["중도탈락률", 2025, None, 5, None, "신규 인증", "충족"]])
            assert (await send(client, typed)).json()["imported"] == 1
            await client.post("/tenant/years", json={"year": 2025, "track": "new"})
            await client.get("/ieqas/verdict", headers=PAST)  # calculates the empty year
            row = (await history(client))[2025]
            assert (row["state"], row["verdict"], len(row["values"])) == ("input", "충족", 1)

            await upload(client, "student-info", STUDENT_HEADERS, [student_row("202500001")], PAST)
            row = (await history(client))[2025]
            assert (row["state"], row["track"], row["core"], row["values"]) == ("input", "new", "정성 실적 대기", [])
            assert row["verdict"] != "충족"
            session.add_all(QualitativeText(tenant_id=tenant.id, eval_year=2025, code=code, doc={}, not_applicable=True,
                                            na_reason="없음", done_at=datetime.now(timezone.utc)) for code in CODES)
            await session.flush()
            assert (await history(client))[2025]["core"] == "정성 실적 완료"
            r = (await send(client, typed)).json()
            assert r["imported"] == 0 and "넣을 필요가 없습니다" in r["errors"][0]["message"]

            await client.post("/tenant/years", json={**START, "track": "monitoring"})
            for headers in (None, NEXT):  # the same list whichever year is on the screen
                rows = await history(client, headers)
                assert [(y, r["state"]) for y, r in rows.items()] == [(2027, "draft"), (2026, "current"), (2025, "input")]
                assert (rows[2027]["verdict"], rows[2027]["core"]) == ("확인용", None)
    run_db(body)


def test_a_closed_year_is_listed_without_예상(run_db) -> None:
    async def body(session):
        tenant, seen = await closable(session)
        async with client_of(session, tenant) as client:
            before = (await history(client))[2026]
            await closing.close(session, tenant.id, 2026, set(seen))
            after = (await history(client))[2026]
        assert after["closed"] and before["verdict"] == f"{after['verdict']} (예상)"
    run_db(body)


def test_the_sample_file_is_read_whole() -> None:
    rows = [r for _, r in past_results.read(SAMPLE.read_bytes())]
    assert len(rows) == 24 and all(isinstance(r, past_results.Row) and r.track and r.verdict for r in rows)
