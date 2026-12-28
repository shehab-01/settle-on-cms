"""보고서 만들기 (work order v1.1, WO-21, 28, 29; api/services/reports.py): what blocks a report for submission, that it shows
the screens' values, the 초안, and the files kept.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import zipfile
from io import BytesIO
from urllib.parse import unquote

import pytest
from lxml import etree
from sqlalchemy import func, select, update

from api.services import closing, tenant_reset, years
from models import AuditLog, ReportFile, ReportInput, RuleConfig, Student
from tests.test_ieqas_recalc_db import make_school
from tests.report_files import SECTION, tables
from tests.test_year_closing_db import closable, settle
from tests.test_year_draft_db import NEXT, START
from tests.test_year_view_db import client_of, full_school

pytestmark = pytest.mark.db


async def make(client, track="monitoring", headers=None, **body):
    return await client.post("/ieqas/reports", json={"track": track, **body}, headers=headers)


async def overview(client, track="monitoring", headers=None) -> dict:
    r = await client.get("/ieqas/reports", params={"track": track}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


async def rows_of_file(client, report_id, headers=None) -> list[list[str]]:
    r = await client.get(f"/ieqas/reports/{report_id}/file", headers=headers)
    assert r.status_code == 200, r.text
    found = tables(etree.fromstring(zipfile.ZipFile(BytesIO(r.content)).read(SECTION)))
    return [[t[at] for at in sorted(t) if at[0] == row] for t in found for row in sorted({at[0] for at in t})]


def test_nothing_is_made_until_everything_is_settled(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            blocks = {b["key"]: b for b in (await overview(client))["blocks"]}
            assert {"claim_reason", "claim_evidence", "disclosure_reason"} <= blocks.keys()
            assert all(b["count"] and b["href"].startswith("/dashboard/") for b in blocks.values())
            r = await make(client)
            assert r.status_code == 409 and "소명 사유 미입력 1건" in r.json()["detail"]
            assert await session.scalar(select(func.count()).select_from(ReportFile)) == 0

            await settle(session, tenant)
            assert (await overview(client))["blocks"] == []  # 공시값 없음 is only a warning
            assert (await make(client)).status_code == 200

            # blank cells the calculation needs: 확정 불가
            await session.execute(update(Student).where(Student.tenant_id == tenant.id).values(entry_track=None))
            [block] = (await overview(client))["blocks"]
            assert (block["key"], block["parts"][0]["label"], block["count"]) == ("undetermined", "언어능력 · 신입", 2)
            r = await make(client)
            assert r.status_code == 409 and "확정 불가 지표 2개" in r.json()["detail"]
    run_db(body)


def test_the_report_has_the_values_of_the_screens(run_db) -> None:
    async def body(session):
        tenant, _ = await closable(session)
        tenant.video30_rule_exists = True  # else the 실태조사 has a 확정 불가 지표
        await session.flush()
        async with client_of(session, tenant) as client:
            keys_of = {"monitoring": ("dropout", "tuition", "law_edu", "lang_new", "lang_enrolled"),
                       "survey": ("tuition", "law_edu", "lang_new", "lang_enrolled")}
            for track, keys in keys_of.items():
                r = await make(client, track)
                assert r.status_code == 200, r.text
                rows = await rows_of_file(client, r.json()["id"])
                for key in keys:
                    screen = (await client.get(f"/ieqas/indicators/{key}")).json()
                    for stage in ("before", "after") if key != "law_edu" else ("before",):
                        cells, ratio = screen[stage]["cells"], f"{float(screen[stage]['ratio']):.2f}"
                        if key == "law_edu":
                            assert any(f"{ratio}\nE=(D/A)×100" in r and f"{cells['enrolled']} (A)" in r for r in rows)
                            continue
                        found = [r for r in rows if r[-1] == ratio and {f"{n:,}" for n in cells.values()} >= set(r[:-1])]
                        assert found, (track, key, stage, cells, ratio)
    run_db(body)


def test_a_changed_rule_changes_the_text(run_db) -> None:
    async def body(session):
        tenant, _ = await closable(session)
        async with client_of(session, tenant) as client:
            async def criteria():
                return {c for r in await rows_of_file(client, (await make(client)).json()["id"]) for c in r}
            assert "60% 이상" in await criteria()
            await session.execute(update(RuleConfig).where(
                RuleConfig.year == 2026, RuleConfig.indicator == "LAW_EDU", RuleConfig.track == "monitoring",
                RuleConfig.tenant_id.is_(None)).values(value=65))
            texts = await criteria()
            assert "65% 이상" in texts and "60% 이상" not in texts
    run_db(body)


def test_the_files_are_kept_and_only_those_of_the_closed_values_are_for_submission(run_db) -> None:
    async def body(session):
        tenant, seen = await closable(session)
        async with client_of(session, tenant) as client:
            first = (await make(client)).json()
            assert (first["file_name"], first["draft"], first["submission"]) == (
                "테스트대학교_2026_모니터링_정량지표_보고서.hwpx", False, False)
            assert (first["with_cover"], first["rule_year"], first["created_by"]) == (True, 2026, "담당")
            await closing.close(session, tenant.id, 2026, set(seen))
            assert not (await overview(client))["files"][0]["submission"]  # made before the 마감

            r = await make(client, with_cover=False)  # a closed year can be reported
            assert r.status_code == 200 and r.json()["submission"], r.text
            state = await overview(client)
            assert state["closed"] and {f["id"]: f["submission"] for f in state["files"]} == {
                first["id"]: False, r.json()["id"]: True}
            assert (await client.put("/ieqas/report-inputs/survey", json={"values": {"video30_rule": "x"}})).status_code == 409

            await closing.reopen(session, tenant.id, 2026, "다시 확인")
            assert [f["submission"] for f in (await overview(client))["files"]] == [False, False]

            r = await client.get(f"/ieqas/reports/{first['id']}/file")
            stored = await session.get(ReportFile, first["id"])
            assert unquote(r.headers["content-disposition"]).endswith(first["file_name"])
            assert r.headers["content-type"] == "application/hwp+zip"
            assert len(r.content) == stored.size_bytes and r.content[:2] == b"PK"
            audit = list(await session.scalars(select(AuditLog).where(
                AuditLog.tenant_id == tenant.id, AuditLog.action == "REPORT_CREATE")))
            assert len(audit) == 2 and audit[0].meta["summary"] == "보고서 만들기: 2026 모니터링"

            # a reset deletes the data, not what was made from it
            await tenant_reset.reset(session, tenant, None)
            assert len((await overview(client))["files"]) == 2
            assert [b["key"] for b in (await overview(client))["blocks"]][0] == "roster"

            other = await make_school(session)
        async with client_of(session, other) as client:
            assert (await client.get(f"/ieqas/reports/{first['id']}/file")).status_code == 404
            assert (await overview(client))["files"] == []
    run_db(body)


def test_a_draft_year_is_always_reported_as_a_draft(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            await client.post("/tenant/years", json=START)
            state = await overview(client, "survey", NEXT)
            assert state["draft"] and state["blocks"] == [] and state["year"] == 2027
            r = await make(client, "survey", NEXT)
            assert r.status_code == 200, r.text
            made = r.json()
            assert made["draft"] and not made["submission"] and made["file_name"].endswith("_실태조사_정량지표_보고서_초안.hwpx")
            content = (await client.get(f"/ieqas/reports/{made['id']}/file", headers=NEXT)).content
            assert "초안 · 확인용 — 제출용 값이 아닙니다" in zipfile.ZipFile(BytesIO(content)).read(SECTION).decode()
            assert (await overview(client, "survey"))["files"] == []  # not among the current year's

            await client.put("/ieqas/report-inputs/survey", json={"values": {"video30_rule": "별첨"}}, headers=NEXT)
            assert (await client.delete("/tenant/years/2027")).status_code == 200
            for model in (ReportFile, ReportInput):
                assert not await session.scalar(select(func.count()).select_from(model).where(
                    model.tenant_id == tenant.id).execution_options(all_years=True))
    run_db(body)


def test_the_cells_written_by_the_staff(run_db) -> None:
    async def body(session):
        tenant, _ = await closable(session)
        tenant.video30_rule_exists = True
        await session.flush()
        async with client_of(session, tenant) as client:
            assert (await overview(client, "survey"))["inputs"] == {"video30_rule": ""}
            assert (await overview(client))["inputs"] == {}

            async def cell():
                rows = await rows_of_file(client, (await make(client, "survey")).json()["id"])
                return rows[next(i for i, r in enumerate(rows) if r == ["제정(규정제출)"]) + 1]
            assert await cell() == [""]
            tenant.video30_rule_text = "학칙 제45조의2"  # 규정 내용 on the 실태조사 screen: there until the cell is saved
            await session.flush()
            assert (await overview(client, "survey"))["inputs"] == {"video30_rule": "학칙 제45조의2"}
            assert await cell() == ["학칙 제45조의2"]
            for text in ("학칙 시행세칙 제12조", "학칙 시행세칙 제12조\r\n(별첨) "):
                r = await client.put("/ieqas/report-inputs/survey", json={"values": {"video30_rule": text}})
                assert r.status_code == 200, r.text
            assert r.json() == {"video30_rule": "학칙 시행세칙 제12조\n(별첨)"} and await cell() == ["학칙 시행세칙 제12조\n(별첨)"]
            for track, values in (("survey", {"x": "1"}), ("survey", {"video30_rule": "가" * 2001}),
                                  ("monitoring", {"video30_rule": "1"}), ("new", {})):
                assert (await client.put(f"/ieqas/report-inputs/{track}", json={"values": values})).status_code == 422
            await client.put("/ieqas/report-inputs/survey", json={"values": {"video30_rule": ""}})
            assert await cell() == [""]  # emptied by the staff: the 규정 내용 does not come back
    run_db(body)


def test_the_cover_says_which_campus_and_new_certification_waits(run_db) -> None:
    async def body(session):
        tenant, seen = await closable(session)
        async with client_of(session, tenant) as client:
            assert (await client.get("/tenant/config")).json()["campus"] == "main"
            assert (await client.put("/tenant/config", json={"campus": "x"})).status_code == 422
            assert (await client.put("/tenant/config", json={"campus": "branch"})).status_code == 200
            assert (await rows_of_file(client, (await make(client)).json()["id"])).count(["학교\n구분", "대학", "본교\n분교", "분교"]) == 1
            assert (await client.get("/ieqas/reports", params={"track": "new"})).status_code == 422
            assert (await make(client, "new")).status_code == 409

            await closing.close(session, tenant.id, 2026, set(seen))  # the closed year keeps it
            await years.leave(session, tenant.id)
            assert (await client.put("/tenant/config", json={"campus": "main"})).status_code == 409
    run_db(body)
