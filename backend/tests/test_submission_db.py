"""제출 파일 준비 (WO-31; api/services/submission.py): the blank form is the 재단's own file, and the 소명 증빙 zip carries the
numbers of the workbook's 명단.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import hashlib
import zipfile
from io import BytesIO
from urllib.parse import unquote

import pytest
from openpyxl import load_workbook
from sqlalchemy import delete, select, update

from api.services import closing, ieqas_recalc
from ieqas.reports import best_practice
from ieqas.reports.appendix import claimants, lists_of, numbered
from models import AuditLog, ClaimEvidenceFile, ExemptionRecord, LawEducationCompletion, Student, TuitionRecord
from tests.test_ieqas_recalc_db import make_school
from tests.test_year_closing_db import closable
from tests.test_year_view_db import client_of, full_school

pytestmark = pytest.mark.db

# the files the 재단 gave (2026), as received
ORIGINALS = {"new": "ed864f31", "monitoring": "43bf59d5", "survey": "a66aff08"}


async def state(client, track="monitoring") -> dict:
    r = await client.get("/ieqas/submission", params={"track": track})
    assert r.status_code == 200, r.text
    return r.json()


async def bundle(client, track="monitoring") -> tuple[str, zipfile.ZipFile, list[tuple]]:
    r = await client.get(f"/ieqas/submission/{track}/evidence")
    assert r.status_code == 200, r.text
    made = zipfile.ZipFile(BytesIO(r.content))
    assert made.testzip() is None
    rows = list(load_workbook(BytesIO(made.read("00_증빙목차.xlsx"))).active.iter_rows(values_only=True))
    assert rows[0] == ("연번", "지표", "학번", "소명 사유", "파일명")
    return unquote(r.headers["content-disposition"].split("''")[1]), made, rows[1:]


def test_the_blank_form_is_the_original(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        async with client_of(session, tenant) as client:
            for track, md5 in ORIGINALS.items():
                assert (await state(client, track))["form"]
                r = await client.get(f"/ieqas/submission/{track}/form")
                assert r.status_code == 200 and hashlib.md5(r.content).hexdigest().startswith(md5)
                assert unquote(r.headers["content-disposition"]).endswith((await state(client, track))["form"])
            assert (await client.get("/ieqas/submission/x/form")).status_code == 422
            tenant.eval_year = 2031
            await session.flush()
            assert (await client.get("/ieqas/submission/monitoring/form")).status_code == 404
    run_db(body)


def test_the_numbers_are_those_of_the_lists(run_db) -> None:
    async def body(session):
        tenant, _ = await closable(session)
        tenant.name = "가나/대학교"
        await session.flush()
        async with client_of(session, tenant) as client:
            for track in ORIGINALS:
                lists = lists_of((await ieqas_recalc.compute(session, tenant, track)).outcomes)
                expected = {(e.seq, e.student_no) for entries in lists.values() for e in claimants(entries)}
                assert expected
                for entries in lists.values():
                    assert [e.seq for e in entries] == list(range(1, len(entries) + 1))
                name, made, rows = await bundle(client, track)
                assert name == (await state(client, track))["evidence_zip"] == "가나 대학교_소명증빙.zip"
                assert {(r[0], r[2]) for r in rows} == expected and all(r[3] for r in rows)
                files = {n for n in made.namelist() if n != "00_증빙목차.xlsx"}
                assert files == {r[4] for r in rows}
                assert len(files) == len(rows)
                assert all(r[4].rsplit("/", 1)[-1].startswith(f"{r[0]:03d}_") and made.read(r[4]) for r in rows)
                tops = {f.split("/")[0] for f in files}
                assert ("중도탈락" in tops) == (track != "survey") and tops <= {"중도탈락", "등록금", "법령", "언어능력"}
                claims = (await state(client, track))["claims"]
                assert (claims["total"], claims["attached"], claims["missing"]) == (len(expected), len(expected), 0)
            logged = (await session.scalars(select(AuditLog).where(
                AuditLog.tenant_id == tenant.id, AuditLog.action == "CLAIM_EVIDENCE_DOWNLOAD"))).all()
            assert len(logged) == len(ORIGINALS)
    run_db(body)


def test_missing_evidence_is_counted_as_the_closing_check_counts_it(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            async def blocked() -> int:
                found = await closing.check(session, tenant.id, 2026)
                return next(i["count"] for i in found["items"] if i["key"] == "claim_evidence")

            claims = (await state(client))["claims"]
            assert claims["missing"] == await blocked() > 0
            _, _, rows = await bundle(client)
            assert sum(r[4].startswith("(파일 없음") for r in rows) == claims["total"] - claims["attached"] > 0

            await session.execute(delete(ClaimEvidenceFile).where(ClaimEvidenceFile.tenant_id == tenant.id))
            assert (await state(client))["claims"]["attached"] == 0
    run_db(body)


def test_without_a_claim_there_is_nothing_to_download(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        await session.execute(delete(ExemptionRecord).where(ExemptionRecord.tenant_id == tenant.id))
        for model in (TuitionRecord, LawEducationCompletion):
            await session.execute(update(model).where(model.tenant_id == tenant.id).values(is_claim=False))
        async with client_of(session, tenant) as client:
            assert (await state(client))["claims"]["total"] == 0
            assert (await client.get("/ieqas/submission/monitoring/evidence")).status_code == 409
    run_db(body)


def test_the_ticks_are_kept_by_track_and_work_after_the_closing(run_db) -> None:
    async def body(session):
        tenant, seen = await closable(session)
        async with client_of(session, tenant) as client:
            r = await client.post("/tenant/years/2026/close", json={"acknowledged": seen})
            assert r.status_code == 200, r.text
            r = await client.put("/ieqas/submission/survey/checks", json={"checks": {"evidence": True}})
            assert r.status_code == 200 and r.json() == {"evidence": True, "best_practice": False}
            assert (await state(client, "survey"))["checks"]["evidence"]
            assert not (await state(client))["checks"]["evidence"]
            r = await client.put("/ieqas/submission/survey/checks", json={"checks": {"evidence": False}})
            assert not r.json()["evidence"]
            assert (await client.put("/ieqas/submission/survey/checks", json={"checks": {"x": True}})).status_code == 422
            inputs = (await client.get("/ieqas/reports", params={"track": "survey"})).json()["inputs"]
            assert not any(k.startswith("ready.") for k in inputs)  # not a text of the report
    run_db(body)


def test_the_cover_and_the_values_for_the_best_practice(run_db) -> None:
    async def body(session):
        tenant, seen = await closable(session)
        tenant.name, tenant.campus = "=한국대학교", "branch"
        async with client_of(session, tenant) as client:
            async def values() -> list[list]:
                r = await client.get("/ieqas/submission/monitoring/best-practice/values")
                assert r.status_code == 200, r.text
                assert unquote(r.headers["content-disposition"].split("''")[1]) == names["values"]
                return [list(row) for row in load_workbook(BytesIO(r.content)).active.iter_rows(values_only=True)]
            names = (await state(client))["best_practice"]
            assert names == {"cover": "한국대학교_2026_우수사례_표지.hwpx", "values": "한국대학교_2026_우수사례_근거자료.xlsx"}
            r = await client.get("/ieqas/submission/monitoring/best-practice/cover", params={"name_open": False})
            assert r.status_code == 200 and unquote(r.headers["content-disposition"].split("''")[1]) == names["cover"]
            page = zipfile.ZipFile(BytesIO(r.content)).read("Contents/section0.xml").decode()
            assert all(t in page for t in ("=한국대학교", ">분교<", "비공개(×)", ">2026<"))
            assert (await client.get("/ieqas/submission/monitoring/best-practice/cover")).status_code == 422  # not assumed
            for file in ("cover?name_open=true", "values"):
                assert (await client.get(f"/ieqas/submission/x/best-practice/{file}")).status_code == 422

            rows = await values()
            assert rows[0][0] == "2026년 우수사례 보고서 근거 자료 · =한국대학교 (모니터링)"
            assert "2025.9.1.~2026.8.31." in rows[1][0] and rows[3][0].startswith("마감 전")
            shown = {r[1]: r for r in rows[6:]}
            calc = await ieqas_recalc.compute(session, tenant, "monitoring")
            for key, name in best_practice.NAMES.items():
                after = calc.outcomes[key].after
                assert shown[name][6] == f"{after.ratio:.2f}" and shown[name][7] == after.threshold
            students = (await session.execute(select(Student.student_no, Student.name).where(Student.tenant_id == tenant.id))).all()
            text = "\n".join(str(c) for r in rows for c in r if c)
            assert students and not [s for s in students if s.student_no in text or s.name in text]

            assert (await client.post("/tenant/years/2026/close", json={"acknowledged": seen})).status_code == 200
            assert (await values())[3][0] == "마감한 값입니다."
            r = await client.put("/ieqas/submission/monitoring/checks", json={"checks": {"best_practice": True}})
            assert r.json()["best_practice"] and not (await state(client, "new"))["checks"]["best_practice"]
    run_db(body)


def test_file_names() -> None:
    taken: set[str] = set()
    assert numbered(3, "납부.PDF", taken) == "003_납부.PDF"
    assert numbered(3, "납부.pdf", taken) == "003_납부 (2).pdf"
    assert numbered(12, "../a:b.zip", taken) == "012__a_b.zip"
    assert numbered(1, "이름", taken) == "001_이름"
