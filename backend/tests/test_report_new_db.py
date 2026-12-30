"""The 신규인증 report and its 별첨2 on the server (WO-33, 5 and 6): 정성 미완, 제출용, the zip, the 마감 warning.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import zipfile
from io import BytesIO
from urllib.parse import unquote

import pytest
from lxml import etree
from openpyxl import load_workbook
from sqlalchemy import select

from ieqas.qualitative import CODES
from models import AuditLog
from tests.report_files import SECTION, tables
from tests.test_qualitative import jpeg, p, png
from tests.test_qualitative_db import BUDGET_FORM, PROGRAM_FORM, URL, attach, draw, picture, signed_in, text
from tests.test_reports_db import make, overview
from tests.test_year_closing_db import closable
from tests.test_year_view_db import client_of

pytestmark = pytest.mark.db
MISSING = "[미작성: 정성 실적 자료에서 입력]"


FORMS = {"1-1": BUDGET_FORM, "2-2": PROGRAM_FORM, "2-3": PROGRAM_FORM}


async def write(client, code, *blocks, done=True, **kwargs) -> None:
    version = (await client.get(f"{URL}/{code}")).json()["version"]
    r = await client.put(f"{URL}/{code}", json={**text(version, *blocks, **kwargs), "form": FORMS.get(code)})
    assert r.status_code == 200, r.text
    if done:
        r = await client.put(f"{URL}/{code}/done", json={"version": r.json()["version"], "done": True})
        assert r.status_code == 200, r.text


async def package(client, made) -> zipfile.ZipFile:
    return zipfile.ZipFile(BytesIO((await client.get(f"/ieqas/reports/{made['id']}/file")).content))


def test_a_report_with_unfinished_texts_is_made_but_never_for_submission(run_db) -> None:
    async def body(session):
        tenant, _ = await closable(session)
        tenant.name, tenant.track, tenant.video30_rule_text = "한국대학교", "new", "학칙 제35조"
        tenant.video30_rule_exists = True
        async with client_of(session, tenant) as client:
            await signed_in(session, tenant)
            state = await overview(client, "new")
            assert state["blocks"] == [] and state["inputs"] == {"video30_rule": "학칙 제35조"}
            image = await draw(client, png(30, 20))
            await write(client, "1-1", p("국제화 목표"), picture(image))
            await write(client, "1-2", p("쓰는 중"), done=False)
            await write(client, "2-3", na=True, reason="기숙사 없음")

            r = await make(client, "new")
            assert r.status_code == 200, r.text
            made = r.json()
            assert made["unfinished"] and not made["draft"] and made["file_name"] == "한국대학교_2026_신규인증_보고서_초안.hwpx"
            pack = await package(client, made)
            content = pack.read(SECTION).decode()
            assert content.count(MISSING) == 3 and "초안 · 확인용" not in content
            assert all(t in content for t in ("국제화 목표", "쓰는 중", "사유: 기숙사 없음", "학칙 제35조"))
            assert pack.read("BinData/qualitative1.png") == png(30, 20)

            async def warning():
                items = (await client.get("/tenant/years/2026/check")).json()["items"]
                return next(i for i in items if i["key"] == "qualitative")
            assert ((await warning())["label"], (await warning())["count"], (await warning())["level"]) == ("정성 미완", 4, "warning")

            await write(client, "1-2", p("다 썼다"))
            for code in ("2-2", "3-2", "3-3"):
                await write(client, code, p(f"글 {code}"))
            assert (await warning())["count"] == 0
            made = (await make(client, "new")).json()
            assert not made["unfinished"] and not made["submission"]  # 확인용: the year is open
            assert made["file_name"] == "한국대학교_2026_신규인증_보고서.hwpx"
            assert MISSING not in (await package(client, made)).read(SECTION).decode()

            keys = [i["key"] for i in (await client.get("/tenant/years/2026/check")).json()["items"] if i["count"]]
            assert (await client.post("/tenant/years/2026/close", json={"acknowledged": keys})).status_code == 200
            made = (await make(client, "new")).json()
            assert made["submission"] and not made["unfinished"]
            assert not (await make(client, "monitoring")).json()["submission"]  # closed for 신규인증
    run_db(body)


def test_a_year_closed_with_unfinished_texts_has_no_file_for_submission(run_db) -> None:
    async def body(session):
        tenant, _ = await closable(session)
        tenant.track = "new"
        async with client_of(session, tenant) as client:
            await signed_in(session, tenant)
            keys = [i["key"] for i in (await client.get("/tenant/years/2026/check")).json()["items"] if i["count"]]
            assert "qualitative" in keys
            r = await client.post("/tenant/years/2026/close", json={"acknowledged": [k for k in keys if k != "qualitative"]})
            assert r.status_code == 409 and "정성 미완 6개" in r.json()["detail"]
            assert (await client.post("/tenant/years/2026/close", json={"acknowledged": keys})).status_code == 200
            made = (await make(client, "new")).json()
            assert made["unfinished"] and not made["submission"]
    run_db(body)


def test_the_warning_is_only_for_new_certification(run_db) -> None:
    async def body(session):
        tenant, _ = await closable(session)
        async with client_of(session, tenant) as client:
            assert tenant.track != "new"
            items = (await client.get("/tenant/years/2026/check")).json()["items"]
            assert next(i["count"] for i in items if i["key"] == "qualitative") == 0
            assert not (await make(client)).json()["unfinished"]
    run_db(body)


def test_the_proofs_are_zipped_as_the_preview_shows_them(run_db) -> None:
    async def body(session):
        tenant, _ = await closable(session)
        tenant.name = "한국/대학교"
        async with client_of(session, tenant) as client:
            await signed_in(session, tenant)
            url = "/ieqas/submission/new/proofs"
            r = await client.get(url)
            assert r.status_code == 409 and "별첨2" in r.json()["detail"]
            assert (await client.get("/ieqas/submission/monitoring/proofs")).status_code == 409
            contents = {}
            for code, name in (("3-3", "만족도.jpg"), ("1-1", "예산.pdf"), ("1-1", "예산.pdf"), ("1-1", "빼기.pdf")):
                content = jpeg() if name.endswith("jpg") else f"%PDF-{len(contents)}".encode()
                r = await attach(client, code, name, content)
                assert r.status_code == 201, r.text
                contents[r.json()["id"]] = content
                if name == "빼기.pdf":
                    await client.patch(f"{URL}/files/{r.json()['id']}", json={"is_proof": False})

            shown = (await client.get(URL)).json()["proofs"]
            r = await client.get(url)
            assert r.status_code == 200
            assert unquote(r.headers["content-disposition"].split("''")[1]) == shown["zip"] == "한국 대학교_정성증빙.zip"
            made = zipfile.ZipFile(BytesIO(r.content))
            assert made.testzip() is None
            assert made.namelist() == [f"{f['name']}/{x['name']}" for f in shown["folders"] for x in f["files"]]
            assert [n.split("/")[1][:4] for n in made.namelist()] == ["001_", "002_", "003_"]
            *budgets, last = [made.read(n) for n in made.namelist()]  # added at the same moment here: either order
            assert sorted(budgets) == [b"%PDF-1", b"%PDF-2"] and last == jpeg()
            [log] = (await session.scalars(select(AuditLog).where(
                AuditLog.tenant_id == tenant.id, AuditLog.action == "QUALITATIVE_PROOFS_DOWNLOAD"))).all()
            assert log.meta["after"] == {"files": 3}
            assert len(shown["folders"]) == len(CODES)
    run_db(body)


def test_the_report_and_the_workbook_have_the_same_numbers(run_db) -> None:
    """WO-33, 2-1: "해당 지표값은 보고서에 입력한 값과 동일하게 작성되어야 함"."""
    async def body(session):
        tenant, _ = await closable(session)
        tenant.track, tenant.video30_rule_exists, tenant.video30_rule_text = "new", True, "학칙 제35조"
        async with client_of(session, tenant) as client:
            await signed_in(session, tenant)

            async def warned() -> list[str]:
                r = await client.get("/ieqas/submission?track=new")
                assert r.status_code == 200, r.text
                return [w for w in r.json()["form_warnings"] if "시트" in w]
            assert await warned() == ["A-1 시트 11군데, B-2 시트 8군데, B-3 시트 8군데가 비어 있습니다. 정성 실적 자료에서 입력하세요"]
            await write(client, "1-1", p("글"))
            await write(client, "2-2", p("글"))
            await write(client, "2-3", na=True, reason="없음")
            assert await warned() == []

            r = await client.get("/ieqas/submission/new/filled")
            assert r.status_code == 200, r.text
            wb = load_workbook(BytesIO(r.content), data_only=True)
            a1, b2, b3 = (next(ws for ws in wb if ws.title.startswith(n)) for n in ("A-1", "B-2", "B-3"))
            assert [a1[c].value for c in ("C5", "D5", "E5", "D16", "E21")] == [3.5, 282, 1.24, 0.21, 95]
            assert (b2["B6"].value, b2["C6"].value, b2["E19"].value, round(b2["F19"].value * 100, 1)) == ("Y", "학칙 제35조", 48, 17)
            assert b3["D10"].value is None and b3["C14"].value == "소 계 (   )개"  # 해당없음

            root = etree.fromstring((await package(client, (await make(client, "new")).json())).read(SECTION))
            printed = [" | ".join(t.values()) for t in tables(root)]
            assert any(t.endswith("3.5 | 282 | 1.24") for t in printed) and any("95.00%" in t for t in printed)
            assert any("소 계( 1 )개 | 48 | 17.0" in t for t in printed)

            tenant.track = "monitoring"  # the numbers stay; the other tracks have no such sheets
            await session.flush()
            assert not [w for w in (await client.get("/ieqas/submission?track=monitoring")).json()["form_warnings"] if "시트" in w]
    run_db(body)
