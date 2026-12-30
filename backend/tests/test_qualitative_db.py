"""정성 실적 자료 (WO-33; api/routers/qualitative.py): saving, 완료, files and pictures, and what a year does with them.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import gzip
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select, update

from api.deps import get_current_user
from api.services import closing, qualitative, tenant_reset
from models import AuditLog, QualitativeFile, QualitativeImage, QualitativeText, User, YearClosingFile
from models.ieqas import QUALITATIVE_CODES
from ieqas.qualitative import CODES
from tests.test_qualitative import doc, jpeg, p, png
from tests.test_year_closing_db import closable
from tests.test_year_view_db import client_of, full_school

pytestmark = pytest.mark.db
URL = "/ieqas/qualitative"
NEXT, PAST = {"X-Eval-Year": "2027"}, {"X-Eval-Year": "2025"}


def text(version, *blocks, na=False, reason="") -> dict:
    return {"version": version, "doc": doc(*blocks), "not_applicable": na, "na_reason": reason}


def picture(image_id) -> dict:
    return {"type": "image", "attrs": {"id": image_id}}


async def attach(client, code="1-1", name="예산.pdf", content=b"%PDF-1", headers=None):
    return await client.post(f"{URL}/{code}/files", headers=headers, files={"file": (name, content)})


async def draw(client, content=None, headers=None) -> str:
    r = await client.post(f"{URL}/images", headers=headers, files={"file": ("a.png", content or png())})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def signed_in(session, tenant) -> User:
    """A stored user, for what is kept with a name."""
    from main import app
    user = User(tenant_id=tenant.id, email="qualitative@test.local", name="담당", role="admin", status="active", password_hash="x")
    session.add(user)
    await session.flush()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=user.id, tenant_id=tenant.id, status="active", role="admin", name="담당", password_hash="x")
    return user


def test_the_codes_of_the_tables_are_those_of_the_form() -> None:
    assert QUALITATIVE_CODES == CODES


def test_a_text_is_saved_and_marked_done(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            await signed_in(session, tenant)
            got = (await client.get(URL)).json()
            assert (got["settled"], got["total"], {i["state"] for i in got["indicators"]}) == (0, 6, {"none"})
            one = (await client.get(f"{URL}/1-1")).json()
            assert (one["version"], one["state"], one["last_year"], one["updated_at"]) == (0, "none", None, None)
            assert one["sections"] and one["doc"] == doc()
            assert (await client.get(f"{URL}/2-1")).status_code == 404
            assert (await client.put(f"{URL}/2-1", json=text(0, p("a")))).status_code == 404

            r = (await client.put(f"{URL}/1-1", json=text(0, p("국제화"), {"type": "script"}))).json()
            assert (r["version"], r["state"], r["done"], r["updated_by"]) == (1, "writing", False, "담당")
            assert r["doc"] == doc(p("국제화"))
            r = (await client.put(f"{URL}/1-1/done", json={"version": 1, "done": True})).json()
            assert (r["version"], r["state"]) == (2, "done")
            assert (await client.get(URL)).json()["settled"] == 1

            # the same text again changes nothing; another text takes the 완료 away
            r = (await client.put(f"{URL}/1-1", json=text(2, p("국제화")))).json()
            assert (r["version"], r["state"]) == (2, "done")
            r = (await client.put(f"{URL}/1-1", json=text(2, p("국제화 2")))).json()
            assert (r["version"], r["state"]) == (3, "writing")

            # somebody who still has the older one cannot overwrite it
            for path, sent in ((f"{URL}/1-1", text(2, p("x"))), (f"{URL}/1-1/done", {"version": 2, "done": True})):
                r = await client.put(path, json=sent)
                assert r.status_code == 409 and "먼저 저장했습니다" in r.json()["detail"]
            assert (await client.get(f"{URL}/1-1")).json()["doc"] == doc(p("국제화 2"))
        logs = [a.meta["summary"] for a in await session.scalars(select(AuditLog).where(
            AuditLog.tenant_id == tenant.id, AuditLog.target_type == "qualitative"))]
        assert len(logs) == 1 and "완료: Ⅰ-1" in logs[0]
    run_db(body)


def test_not_applicable_needs_a_reason_and_done_needs_a_text(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            await signed_in(session, tenant)
            for sent in (text(0, p(" ")), text(1, p("a"), na=True, reason=" ")):
                v = (await client.put(f"{URL}/3-2", json=sent)).json()["version"]
                assert (await client.put(f"{URL}/3-2/done", json={"version": v, "done": True})).status_code == 422
            six = {i["code"]: i for i in (await client.get(URL)).json()["indicators"]}
            assert six["3-2"]["state"] == "writing" and six["3-2"]["needs_reason"] and not six["1-1"]["needs_reason"]
            r = (await client.put(f"{URL}/3-2", json=text(v, p("a"), na=True, reason="운영하지 않음"))).json()
            assert r["state"] == "writing" and r["doc"] == doc(p("a"))  # the text is kept
            r = (await client.put(f"{URL}/3-2/done", json={"version": r["version"], "done": True})).json()
            assert r["state"] == "na" and (await client.get(URL)).json()["settled"] == 1
            r = (await client.put(f"{URL}/3-2/done", json={"version": r["version"], "done": False})).json()
            assert r["state"] == "writing"
            assert (await client.put(f"{URL}/3-2", json=text(r["version"], reason="가" * 2001))).status_code == 422
    run_db(body)


def test_files_are_kept_with_the_indicator(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            await signed_in(session, tenant)
            f = (await attach(client)).json()
            assert (f["is_proof"], f["report_page"], f["ai_allowed"]) == (True, None, False)
            assert (await attach(client, name="발표.pptx")).status_code == 201
            for name, content in (("a.exe", b"x"), ("a.html", b"x"), ("a.pdf", b""), ("noext", b"x")):
                assert (await attach(client, name=name, content=content)).status_code == 422, name
            assert (await attach(client, code="9-9")).status_code == 404

            got = (await client.get(URL)).json()
            assert next(i for i in got["indicators"] if i["code"] == "1-1")["state"] == "writing"
            assert got["proofs"]["count"] == 2 and got["proofs"]["zip"] == f"{tenant.name}_정성증빙.zip"
            assert len(got["proofs"]["folders"]) == 6 and len(got["proofs"]["missing_pages"]) == 2
            own = f"{URL}/files/{f['id']}"
            assert (await client.patch(own, json={"report_page": 12})).json()["report_page"] == 12
            assert (await client.patch(own, json={"is_proof": False})).json()["report_page"] == 12
            assert (await client.patch(own, json={"report_page": 0})).status_code == 422
            assert (await client.patch(own, json={"report_page": None})).json()["report_page"] is None
            assert (await client.get(URL)).json()["proofs"]["count"] == 1

            # AI 참고 only with the confirmation; taking it back needs none
            assert (await client.patch(own, json={"ai_allowed": True})).status_code == 422
            assert (await client.patch(own, json={"ai_allowed": True, "no_personal_data": True})).json()["ai_allowed"]
            row = await session.scalar(select(QualitativeFile).where(QualitativeFile.file_name == "예산.pdf"))
            assert row.no_personal_data_at and row.no_personal_data_by
            assert not (await client.patch(own, json={"ai_allowed": False})).json()["ai_allowed"]
            assert row.no_personal_data_at is None

            r = await client.get(own)
            assert r.content == b"%PDF-1" and r.headers["x-content-type-options"] == "nosniff"
            assert r.headers["content-disposition"].startswith("attachment")
            assert (await client.delete(own)).status_code == 200 and (await client.get(own)).status_code == 404
        actions = sorted(a.action for a in await session.scalars(select(AuditLog).where(
            AuditLog.tenant_id == tenant.id, AuditLog.target_type == "qualitative")))
        assert actions == sorted(["QUALITATIVE_FILE_CREATE"] * 2 + ["QUALITATIVE_FILE_AI"] * 2
                                 + ["QUALITATIVE_FILE_DOWNLOAD", "QUALITATIVE_FILE_DELETE"])
    run_db(body)


def test_pictures_belong_to_the_school(run_db) -> None:
    async def body(session):
        tenant, other = await full_school(session), await full_school(session)
        async with client_of(session, other) as client:
            await signed_in(session, other)
            foreign = await draw(client)
            theirs = (await attach(client)).json()["id"]
        async with client_of(session, tenant) as client:
            for bad in (b"<svg onload=alert(1)>", b"GIF89a" + bytes(30), b"\x89PNG", b"x" * (qualitative.IMAGE_BYTES + 1)):
                assert (await client.post(f"{URL}/images", files={"file": ("a.png", bad)})).status_code == 422
            own = await draw(client, jpeg())
            r = await client.get(f"{URL}/images/{own}")
            assert r.content == jpeg() and r.headers["content-type"] == "image/jpeg"
            assert r.headers["x-content-type-options"] == "nosniff"
            for method, path in (("GET", f"images/{foreign}"), ("GET", f"files/{theirs}"), ("DELETE", f"files/{theirs}"),
                                 ("PATCH", f"files/{theirs}")):
                assert (await client.request(method, f"{URL}/{path}", json={"is_proof": False})).status_code == 404
            r = (await client.put(f"{URL}/1-2", json=text(0, picture(own), picture(foreign)))).json()
            assert r["doc"] == doc(picture(own)) and r["state"] == "writing"
            assert (await client.put(f"{URL}/1-2", json=text(1, *[picture(own)] * 21))).status_code == 422

            # one taken out of the text stays a day, then goes with the next 완료
            unused, fresh = await draw(client), await draw(client)
            await session.execute(update(QualitativeImage).where(QualitativeImage.id.in_([own, unused])).values(
                created_at=func.now() - timedelta(days=2)))
            assert (await client.put(f"{URL}/1-2/done", json={"version": 1, "done": True})).status_code == 200
            left = [(await client.get(f"{URL}/images/{i}")).status_code for i in (own, unused, fresh)]
            assert left == [200, 404, 200]
    run_db(body)


def test_the_next_year_takes_the_text_over(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            await signed_in(session, tenant)
            await client.post("/tenant/years", json={"year": 2025, "track": "monitoring"})
            image = await draw(client, headers=PAST)
            old = (await client.put(f"{URL}/1-1", headers=PAST, json=text(0, p("작년"), picture(image)))).json()
            await client.put(f"{URL}/1-1/done", headers=PAST, json={"version": 1, "done": True})
            await attach(client, headers=PAST)

            one = (await client.get(f"{URL}/1-1")).json()
            assert (one["last_year"], one["state"], one["files"]) == (2025, "none", [])
            assert (await client.post(f"{URL}/1-2/copy-last-year", json={"version": 0})).status_code == 422
            r = await client.post(f"{URL}/1-1/copy-last-year", json={"version": 0})
            assert r.status_code == 200, r.text
            words, new = r.json()["doc"]["content"]
            assert words == p("작년") and new["attrs"]["id"] != image and r.json()["state"] == "writing"
            assert (await client.get(f"{URL}/images/{new['attrs']['id']}")).content == png()
            assert (await client.get(f"{URL}/images/{image}")).status_code == 200  # the page asks without the year
            await client.put(f"{URL}/1-1", json=text(1, p("올해")))
            past = (await client.get(f"{URL}/1-1", headers=PAST)).json()
            assert past["doc"] == old["doc"] and past["state"] == "done" and len(past["files"]) == 1
    run_db(body)


def test_a_reset_keeps_them_a_closing_copies_them_a_deleted_draft_backs_them_up(run_db) -> None:
    async def body(session):
        tenant, _ = await closable(session)
        async with client_of(session, tenant) as client:
            await signed_in(session, tenant)
            await client.post("/tenant/years", json={"year": 2027, "track": "survey",
                                                     "tuition_basis_option": "option2", "law_basis_option": "option1"})
            for headers in (None, NEXT):
                image = await draw(client, png(4, 4) if headers else png(), headers=headers)
                r = await client.put(f"{URL}/2-3", headers=headers, json=text(0, p("글"), picture(image)))
                assert r.status_code == 200, r.text
                assert (await attach(client, headers=headers)).status_code == 201
            assert (await client.get(URL, headers=NEXT)).json()["proofs"]["zip"].endswith("_초안.zip")

            async def rows(year):
                return [await session.scalar(select(func.count()).select_from(m.__table__).where(
                    m.__table__.c.tenant_id == tenant.id, m.__table__.c.eval_year == year))
                    for m in (QualitativeText, QualitativeFile, QualitativeImage)]
            assert await rows(2026) == await rows(2027) == [1, 1, 1]

            r = await client.delete("/tenant/years/2027")
            assert r.status_code == 200, r.text
            assert await rows(2027) == [0, 0, 0] and await rows(2026) == [1, 1, 1]
            from models import TenantBackup
            b = await session.scalar(select(TenantBackup).where(TenantBackup.tenant_id == tenant.id))
            content = await session.scalar(select(TenantBackup.__table__.c.content).where(TenantBackup.id == b.id))
            assert {len(json.loads(gzip.decompress(content))["tables"][n]) for n in tenant_reset.WRITTEN_TABLES} == {1}

            found = await closing.check(session, tenant.id, 2026)
            keys = [i["key"] for i in found["items"] if i["count"]]
            r = await client.post("/tenant/years/2026/close", json={"acknowledged": keys})
            assert r.status_code == 200, r.text
            [c] = (await client.get("/tenant/years/closings")).json()
            copy = json.loads(gzip.decompress((await client.get(f"/tenant/years/closings/{c['id']}/copy")).content))["tables"]
            assert copy["qualitative_texts"][0]["doc"]["content"][0] == p("글")
            assert "content" not in copy["qualitative_files"][0] and "content" not in copy["qualitative_images"][0]
            kept = set(await session.scalars(select(YearClosingFile.sha256).where(YearClosingFile.tenant_id == tenant.id)))
            assert {copy[n][0]["sha256"] for n in ("qualitative_files", "qualitative_images")} <= kept
            assert (await client.put(f"{URL}/2-3", json=text(1, p("x")))).status_code == 409
            assert (await client.get(f"{URL}/2-3")).json()["state"] == "writing"

        await tenant_reset.reset(session, tenant, None)
        assert await rows(2026) == [1, 1, 1]
    run_db(body)


# ───────────── 별첨1 표 입력 (WO-33, 2-1) ─────────────

BUDGET_FORM = {"basis": "1", "staff": "3.5", "students": "282", "office": "320000000", "total": "150000000000",
               "items": [{"planned": "180", "spent": "171"}, {"planned": "60", "spent": "52"}, {"planned": "80", "spent": "66"}]}
PROGRAM_FORM = {"basis": "2", "enrolled": ["", "296"], "terms": [
    {"students": "282", "programs": [{"name": "멘토링", "count": "48"}]},
    {"students": "296", "programs": [{"name": "멘토링", "count": "52"}]}]}


async def new_school(session):
    tenant = await full_school(session)
    tenant.track, tenant.video30_rule_exists, tenant.video30_rule_text = "new", None, None
    await session.flush()
    await signed_in(session, tenant)
    return tenant


async def put(client, code, form, headers=None, rule=None, **kwargs) -> dict:
    version = (await client.get(f"{URL}/{code}", headers=headers)).json()["version"]
    r = await client.put(f"{URL}/{code}", headers=headers, json={**text(version, p("글"), **kwargs), "form": form, "rule": rule})
    assert r.status_code == 200, r.text
    return r.json()


async def finish(client, code, headers=None):
    version = (await client.get(f"{URL}/{code}", headers=headers)).json()["version"]
    return await client.put(f"{URL}/{code}/done", headers=headers, json={"version": version, "done": True})


def test_only_the_new_track_has_the_tables(run_db) -> None:
    async def body(session):
        tenant = await new_school(session)
        async with client_of(session, tenant) as client:
            shown = {c: (await client.get(f"{URL}/{c}")).json() for c in CODES}
            assert [c for c in CODES if shown[c]["form"] is not None] == ["1-1", "2-2", "2-3"]
            assert [c for c in CODES if shown[c]["rule"] is not None] == ["2-2"]
            assert (await put(client, "1-1", {**BUDGET_FORM, "staff": ""}))["form"]["students"] == "282"
            assert (await finish(client, "1-1")).status_code == 422
            tenant.track = "monitoring"
            await session.flush()
            got = await put(client, "1-1", {"staff": "9"})
            assert got["form"] is None and (await finish(client, "1-1")).json()["state"] == "done"
            tenant.track = "new"  # what was typed is still there, and now it counts again
            await session.flush()
            one = (await client.get(f"{URL}/1-1")).json()
            assert (one["form"]["students"], one["form"]["staff"], one["state"]) == ("282", "", "writing")
            assert await qualitative.settled_by_year(session, tenant.id) == {}
            assert await qualitative.unfinished(session, tenant) == 6
    run_db(body)


def test_done_needs_the_text_and_every_number(run_db) -> None:
    async def body(session):
        tenant = await new_school(session)
        async with client_of(session, tenant) as client:
            await put(client, "1-1", {**BUDGET_FORM, "total": ""})
            r = await finish(client, "1-1")
            assert (r.status_code, r.json()["detail"]) == (422, "별첨1 표에 비어 있는 곳이 1군데 있습니다")
            await put(client, "1-1", BUDGET_FORM)
            assert (await finish(client, "1-1")).json()["state"] == "done"
            again = await put(client, "1-1", BUDGET_FORM)
            assert (again["done"], again["state"]) == (True, "done")  # nothing changed
            assert (await put(client, "1-1", {**BUDGET_FORM, "staff": "4"}))["state"] == "writing"
            wrong = await client.put(f"{URL}/1-1", json={**text(again["version"] + 1, p("글")), "form": {"staff": "셋"}})
            assert wrong.status_code == 422 and "숫자만" in wrong.json()["detail"]

            only = await client.put(f"{URL}/2-3", json={**text(0), "form": PROGRAM_FORM})
            assert only.json()["state"] == "writing"  # numbers without a text
            assert (await finish(client, "2-3")).status_code == 422
            await put(client, "2-3", {}, na=True, reason="프로그램 없음")
            assert (await finish(client, "2-3")).json()["state"] == "na"
    run_db(body)


def test_a_save_without_the_table_leaves_it(run_db) -> None:
    async def body(session):
        tenant = await new_school(session)
        async with client_of(session, tenant) as client:
            await put(client, "1-1", BUDGET_FORM)
            r = await client.put(f"{URL}/1-1", json=text(1, p("다른 글")))
            assert r.json()["form"]["staff"] == "3.5"
    run_db(body)


def test_the_rule_is_the_one_of_the_verdict_screen(run_db) -> None:
    async def body(session):
        tenant = await new_school(session)
        async with client_of(session, tenant) as client:
            r = await client.put("/tenant/config", json={"video30_rule_exists": True, "video30_rule_text": "학칙 제40조"})
            assert r.status_code == 200
            assert (await client.get(f"{URL}/2-2")).json()["rule"] == {"exists": True, "text": "학칙 제40조"}
            assert (await put(client, "2-2", PROGRAM_FORM))["rule"]["text"] == "학칙 제40조"  # not sent: not touched
            assert (await finish(client, "2-2")).json()["state"] == "done"
            assert (await qualitative.settled_by_year(session, tenant.id)) == {2026: 1}

            got = await put(client, "2-2", PROGRAM_FORM, rule={"exists": True, "text": "학칙 제41조\n개정 "})
            assert (got["state"], got["rule"]["text"]) == ("writing", "학칙 제41조\n개정")
            config = (await client.get("/tenant/config")).json()
            assert (config["video30_rule_exists"], config["video30_rule_text"]) == (True, "학칙 제41조\n개정")
            log = await session.scalar(select(AuditLog).where(
                AuditLog.tenant_id == tenant.id, AuditLog.target_type == "qualitative", AuditLog.action == "TENANT_CONFIG_UPDATE"))
            assert log.meta["before"]["video30_rule_text"] == "학칙 제40조"

            assert (await finish(client, "2-2")).json()["state"] == "done"
            await client.put("/tenant/config", json={"video30_rule_exists": None, "video30_rule_text": None})
            assert (await client.get(f"{URL}/2-2")).json()["state"] == "writing"
            assert (await qualitative.settled_by_year(session, tenant.id)) == {}
            no = await put(client, "2-2", PROGRAM_FORM, rule={"exists": False, "text": "남은 글"})
            assert no["rule"] == {"exists": False, "text": ""} and (await finish(client, "2-2")).json()["state"] == "done"
    run_db(body)


def test_the_year_after_takes_the_names_and_the_copy_of_a_year_the_numbers(run_db) -> None:
    async def body(session):
        tenant, _ = await closable(session)
        tenant.track = "new"
        await signed_in(session, tenant)
        async with client_of(session, tenant) as client:
            await put(client, "2-3", PROGRAM_FORM)
            r = await client.post("/tenant/years", json={"year": 2027, "track": "new"})
            assert r.status_code == 200, r.text
            assert (await client.get(f"{URL}/2-3", headers=NEXT)).json()["form"]["terms"][0]["programs"] == []
            r = await client.post(f"{URL}/2-3/copy-last-year", headers=NEXT, json={"version": 0})
            term = r.json()["form"]["terms"][0]
            assert (term["students"], term["programs"]) == ("", [{"name": "멘토링", "count": ""}])
            await put(client, "2-3", {**PROGRAM_FORM, "basis": "1"}, headers=NEXT)
            r = await client.post(f"{URL}/2-3/copy-last-year", headers=NEXT, json={"version": 2})
            assert r.json()["form"]["basis"] == "1"  # what is typed for this year stays

            keys = [i["key"] for i in (await closing.check(session, tenant.id, 2026))["items"] if i["count"]]
            assert (await client.post("/tenant/years/2026/close", json={"acknowledged": keys})).status_code == 200
            [c] = (await client.get("/tenant/years/closings")).json()
            copy = json.loads(gzip.decompress((await client.get(f"/tenant/years/closings/{c['id']}/copy")).content))["tables"]
            assert copy["qualitative_texts"][0]["form"]["terms"][0]["students"] == "282"
    run_db(body)
