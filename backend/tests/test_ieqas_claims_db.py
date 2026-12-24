"""소명 입력 and 증빙 (WO-08), 공시 불일치 증빙 (WO-09) through the API against Postgres (Phase 6).

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import dataclasses
from datetime import date

import pytest
from sqlalchemy import select

from api.services import ieqas_upload as up
from ieqas.calc.law_edu import LawAttendanceIn
from models import AuditLog, ClaimEvidenceFile, ExemptionRecord, LawEducationCompletion, TuitionRecord
from tests import ieqas_sample as sample
from tests.test_ieqas_recalc_db import make_school, write
from tests.test_ieqas_screens_db import api

pytestmark = pytest.mark.db


def _data():
    data = sample.sample_data()
    # S09 paid after the basis date (left out of 소명 전) and did not complete 법령교육
    data.tuition[9] = dataclasses.replace(data.tuition[9], paid_date=date(2025, 12, 1))
    data.law_attendance.append(LawAttendanceIn(6, "S09", "P1", False))
    return data


async def _audits(session, tenant, action: str) -> list[AuditLog]:
    return list((await session.scalars(select(AuditLog).where(AuditLog.tenant_id == tenant.id,
                                                              AuditLog.action == action))).all())


def test_code_claims_preview_save_and_audit(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, _data())
        async with api(session, tenant) as client:
            tabs = (await client.get("/ieqas/claims")).json()
            assert {t["indicator"] for t in tabs} >= {"lang_new", "lang_enrolled", "dropout", "tuition", "law_edu"}
            assert next(t for t in tabs if t["indicator"] == "lang_new")["total"] == 1

            screen = (await client.get("/ieqas/claims/lang_enrolled")).json()
            assert screen["kind"] == "code" and len(screen["codes"]) == 9 and not screen["preview"]
            assert {r["student_no"] for r in screen["rows"]} == {f"S{i:02d}" for i in range(10)}  # 재학 on 2026.4.1
            before = screen["before"]["ratio"]

            claim = {"claims": [{"student_no": "S04", "code": 5}, {"student_no": "X01", "code": 9,
                                                                   "other_reason": "위원회 심의"}]}
            preview = (await client.put("/ieqas/claims/lang_enrolled?dry_run=true", json=claim)).json()
            assert preview["preview"] and preview["before"]["ratio"] == before  # 소명 전 never moves
            outside = next(r for r in preview["rows"] if r["student_no"] == "X01")
            assert outside["outside"] and outside["code"] == 9
            assert (await session.scalar(select(ExemptionRecord).where(
                ExemptionRecord.tenant_id == tenant.id, ExemptionRecord.indicator == "lang_enrolled"))) is None

            saved = await client.put("/ieqas/claims/lang_enrolled", json=claim)
            assert saved.status_code == 200, saved.text
            assert saved.json()["ieqas"]["ok"] and not saved.json()["preview"]
            stored = (await session.scalars(select(ExemptionRecord).where(
                ExemptionRecord.tenant_id == tenant.id, ExemptionRecord.indicator == "lang_enrolled"))).all()
            assert {(r.student_no, r.code, r.source) for r in stored} == {("S04", 5, "manual"), ("X01", 9, "manual")}
            [audit] = await _audits(session, tenant, "IEQAS_CLAIMS_UPDATE")
            assert audit.meta["after"]["S04"]["code"] == 5 and audit.meta["before"]["S04"] is None

            # saving the same set again changes nothing and writes no audit
            await client.put("/ieqas/claims/lang_enrolled", json=claim)
            assert len(await _audits(session, tenant, "IEQAS_CLAIMS_UPDATE")) == 1

            bad = [{"claims": [{"student_no": "S04", "code": 10}]},
                   {"claims": [{"student_no": "S04", "code": 1}, {"student_no": "S04", "code": 2}]},
                   {"claims": [{"student_no": "S04", "code": 1, "term": "봄"}]},
                   {"rows": []}]
            for b in bad:
                assert (await client.put("/ieqas/claims/dropout", json=b)).status_code == 422, b
            assert (await client.get("/ieqas/claims/illegal_stay")).status_code == 404

    run_db(body)


def test_pretest_score_is_saved_shown_and_kept_by_a_form_2_upload(run_db) -> None:
    """WO-R4: the score is stored, 기준 미달 is shown without blocking, and form (2), which has no column for it,
    keeps it while the 소명 code stays."""
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, _data())

        def claim(score, code=3):
            return {"claims": [{"student_no": "S04", "code": code, "pretest_score": score}]}

        async def row(client):
            screen = (await client.get("/ieqas/claims/lang_enrolled")).json()
            assert screen["pretest_code"] == 3
            return next(r for r in screen["rows"] if r["student_no"] == "S04")

        async with api(session, tenant) as client:
            assert (await row(client))["pretest_min"] == "81"  # known before a score is typed
            preview = (await client.put("/ieqas/claims/lang_enrolled?dry_run=true", json=claim(80))).json()
            assert next(r for r in preview["rows"] if r["student_no"] == "S04")["pretest_below"]
            for bad in (101, -1, "80.123", "NaN"):
                assert (await client.put("/ieqas/claims/lang_enrolled", json=claim(bad))).status_code == 422, bad
            assert (await client.put("/ieqas/claims/lang_enrolled", json=claim(80.5))).status_code == 200
            saved = await row(client)
            assert (saved["pretest_score"], saved["pretest_below"]) == ("80.5", True)
            [audit] = await _audits(session, tenant, "IEQAS_CLAIMS_UPDATE")
            assert audit.meta["after"]["S04"]["pretest_score"] == "80.50"

            async def upload(code):
                a = await up.analyze(session, tenant, up.official_form("topik"),
                                     f"학번,구분,비고(소명자)\nS04,재학,{code}\n".encode("utf-8-sig"), "2.csv")
                await up.commit(session, tenant, a, uploader="t", acknowledged=True)

            await upload("③")
            assert (await row(client))["pretest_score"] == "80.5"
            await upload("⑤")
            assert (await row(client))["pretest_score"] is None

            # another code does not keep a score
            await client.put("/ieqas/claims/lang_enrolled", json=claim(90, code=5))
            assert (await row(client))["pretest_score"] is None

    run_db(body)


def test_row_claims_mark_the_form_rows(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, _data())
        async with api(session, tenant) as client:
            tuition = (await client.get("/ieqas/claims/tuition")).json()
            assert tuition["kind"] == "row"
            assert [(r["student_no"], r["key"], r["claimed"]) for r in tuition["rows"]] == [("S09", "2025-2", False)]

            mark = {"rows": [{"student_no": "S09", "key": "2025년도 2학기"}]}
            preview = (await client.put("/ieqas/claims/tuition?dry_run=true", json=mark)).json()
            assert preview["preview"] and preview["rows"][0]["claimed"]
            assert not (await session.scalar(select(TuitionRecord).where(
                TuitionRecord.tenant_id == tenant.id, TuitionRecord.student_no == "S09"))).is_claim

            saved = await client.put("/ieqas/claims/tuition", json=mark)
            assert saved.status_code == 200, saved.text
            assert saved.json()["rows"][0]["claimed"] and saved.json()["rows"][0]["claim_status"] is not None
            rec = await session.scalar(select(TuitionRecord).where(TuitionRecord.tenant_id == tenant.id,
                                                                    TuitionRecord.student_no == "S09"))
            assert rec.is_claim
            [audit] = await _audits(session, tenant, "IEQAS_CLAIMS_UPDATE")
            assert audit.meta["after"] == {"claimed": ["S09 · 2025-2"]}

            law = (await client.get("/ieqas/claims/law_edu")).json()
            rows = {(r["student_no"], r["key"]): r for r in law["rows"]}
            assert ("S09", "P1") in rows and not rows[("S09", "P1")]["completed"]
            assert ("S04", "P1") not in rows  # already counted: a 소명 changes nothing
            assert (await client.put("/ieqas/claims/law_edu", json={"rows": [{"student_no": "S09", "key": "P1"}]})
                    ).status_code == 200
            assert (await session.scalar(select(LawEducationCompletion).where(
                LawEducationCompletion.tenant_id == tenant.id, LawEducationCompletion.student_no == "S09"))).is_claim

            # unmarking: an empty set clears the flag
            await client.put("/ieqas/claims/tuition", json={"rows": []})
            await session.refresh(rec)
            assert not rec.is_claim
            unknown = await client.put("/ieqas/claims/tuition", json={"rows": [{"student_no": "S09", "key": "2024-1"}]})
            assert unknown.status_code == 422 and "업로드된 양식에 없는" in unknown.json()["detail"]
            assert (await client.put("/ieqas/claims/tuition", json={"claims": []})).status_code == 422

    run_db(body)


def test_evidence_files(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, _data())
        async with api(session, tenant) as client:
            sent = await client.post("/ieqas/evidence", data={"indicator": "lang_new", "student_no": "S00"},
                                     files={"file": ("..\\이수증.pdf", b"%PDF-1.4 x", "application/pdf")})
            assert sent.status_code == 201, sent.text
            f = sent.json()
            assert f["file_name"] == "이수증.pdf" and f["ieqas"]["ok"]
            screen = (await client.get("/ieqas/claims/lang_new")).json()
            assert [e["id"] for e in next(r for r in screen["rows"] if r["student_no"] == "S00")["evidence"]] == [f["id"]]

            down = await client.get(f"/ieqas/evidence/{f['id']}")
            assert down.status_code == 200 and down.content == b"%PDF-1.4 x"
            assert "filename*=UTF-8''" in down.headers["content-disposition"]

            for name, content in (("a.exe", b"x"), ("a.pdf", b"")):
                r = await client.post("/ieqas/evidence", data={"indicator": "lang_new", "student_no": "S00"},
                                      files={"file": (name, content, "application/octet-stream")})
                assert r.status_code == 422
            assert (await client.post("/ieqas/evidence", data={"indicator": "illegal_stay", "student_no": "S00"},
                                      files={"file": ("a.pdf", b"x", "application/pdf")})).status_code == 422

            assert (await client.delete(f"/ieqas/evidence/{f['id']}")).status_code == 200
            assert (await session.scalar(select(ClaimEvidenceFile).where(
                ClaimEvidenceFile.tenant_id == tenant.id))) is None
            assert (await client.get(f"/ieqas/evidence/{f['id']}")).status_code == 404
            assert (await client.get("/ieqas/evidence/not-a-uuid")).status_code == 404
            actions = [a.action for a in await _audits(session, tenant, "IEQAS_EVIDENCE_CREATE")] + \
                      [a.action for a in await _audits(session, tenant, "IEQAS_EVIDENCE_DELETE")]
            assert actions == ["IEQAS_EVIDENCE_CREATE", "IEQAS_EVIDENCE_DELETE"]

    run_db(body)


def test_disclosure_mismatch_evidence(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, _data())
        async with api(session, tenant) as client:
            compare = (await client.get("/ieqas/disclosures/compare")).json()
            year = compare["dropout"]["base_year"]
            assert compare["dropout"]["evidence"] == []

            up = await client.post("/ieqas/disclosures/dropout/evidence", data={"base_year": str(year)},
                                   files={"file": ("성적증명서.pdf", b"%PDF y", "application/pdf")})
            assert up.status_code == 201, up.text
            [ev] = up.json()["dropout"]["evidence"]
            assert ev["file_name"] == "성적증명서.pdf"
            assert (await client.get(f"/ieqas/disclosures/evidence/{ev['id']}")).content == b"%PDF y"
            assert (await client.post("/ieqas/disclosures/tuition/evidence", data={"base_year": str(year)},
                                      files={"file": ("a.pdf", b"x", "application/pdf")})).status_code == 404

            after = (await client.delete(f"/ieqas/disclosures/evidence/{ev['id']}")).json()
            assert after["dropout"]["evidence"] == []
            assert [a.action for a in await _audits(session, tenant, "IEQAS_DISCLOSURE_EVIDENCE_CREATE")] == \
                ["IEQAS_DISCLOSURE_EVIDENCE_CREATE"]
            assert len(await _audits(session, tenant, "IEQAS_DISCLOSURE_EVIDENCE_DELETE")) == 1

    run_db(body)


def test_row_claim_reasons(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        data = _data()
        data.law_attendance.pop()  # S09 has no form (7) row
        await write(session, tenant, data)
        async with api(session, tenant) as client:
            screen = (await client.get("/ieqas/claims/tuition")).json()
            assert [r["label"] for r in screen["reasons"]] == ["기준일 이후 납부", "분할납부 완납", "복학자", "기타"]

            def put(indicator, *rows, dry=False):
                return client.put(f"/ieqas/claims/{indicator}{'?dry_run=true' if dry else ''}", json={"rows": list(rows)})

            row = {"student_no": "S09", "key": "2025-2"}
            assert (await put("tuition", {**row, "reason": 9})).status_code == 422
            assert (await put("tuition", {**row, "reason": 4})).status_code == 422  # 기타 needs a 메모
            assert (await put("tuition", {**row, "reason": 4}, dry=True)).status_code == 200  # while typing it
            saved = (await put("tuition", {**row, "reason": 1, "memo": " 10.14 완납 "})).json()
            assert saved["rows"][0] | {"reason": 1, "memo": "10.14 완납", "claimed": True} == saved["rows"][0]
            assert saved == {**(await client.get("/ieqas/claims/tuition")).json(), "ieqas": saved["ieqas"]}  # WO-V5 (6)
            detail = (await client.get("/ieqas/indicators/tuition")).json()
            marked = next(r for r in detail["rows"] if r["student_no"] == "S09" and r["semester"] == "2025-2")
            assert marked["claim_label"] == "기준일 이후 납부" and marked["claim_memo"] == "10.14 완납"
            assert detail["rows"][0]["student_no"] == "S09"  # 소명자 first, re-sorted by the save (WO-V4)
            [audit] = await _audits(session, tenant, "IEQAS_CLAIMS_UPDATE")
            assert audit.meta["after"] == {"claimed": ["S09 · 2025-2 · 기준일 이후 납부 (10.14 완납)"]}
            await put("tuition")
            rec = await session.scalar(select(TuitionRecord).where(TuitionRecord.tenant_id == tenant.id,
                                                                    TuitionRecord.student_no == "S09"))
            await session.refresh(rec)
            assert (rec.is_claim, rec.claim_reason, rec.claim_memo) == (False, None, None)

            # 법령교육: a student without a form (7) row
            law = (await client.get("/ieqas/claims/law_edu")).json()
            no_row = next(r for r in law["rows"] if r["key"] == "@none")
            no, before = no_row["student_no"], law["before"]["ratio"]
            new = {"student_no": no, "key": "@none"}
            assert (await put("law_edu", new)).status_code == 422  # a 사유 is needed to store it
            assert (await put("law_edu", {"student_no": "NOBODY", "key": "@none", "reason": 2})).status_code == 422
            saved = (await put("law_edu", {**new, "reason": 2})).json()
            mine = next(r for r in saved["rows"] if r["student_no"] == no)
            assert mine["claim_status"] == "counted" and mine["needs_evidence"]  # 증빙 필요, and it counts (WO-R1)
            assert saved["after"]["numerator"] == law["after"]["numerator"] + 1 and saved["summary"]["no_evidence"] == 1
            await client.post("/ieqas/evidence", data={"indicator": "law_edu", "student_no": no},
                              files={"file": ("이수증.pdf", b"%PDF", "application/pdf")})
            counted = (await client.get("/ieqas/claims/law_edu")).json()
            mine = next(r for r in counted["rows"] if r["student_no"] == no)
            assert mine["claim_status"] == "counted" and not mine["needs_evidence"]
            assert counted["summary"]["no_evidence"] == 0
            assert counted["before"]["ratio"] == before
            assert counted["after"]["numerator"] == law["after"]["numerator"] + 1
            rows = (await client.get("/ieqas/indicators/law_edu")).json()["attendance"]
            assert rows[-1]["claim_label"] == "사회통합프로그램 5단계 이상" and rows[-1]["counted_after"]
            # it does not leak into the 언어 소명
            assert next(t for t in (await client.get("/ieqas/claims")).json() if t["indicator"] == "lang_enrolled")["total"] == 0
            await put("law_edu")
            assert (await session.scalar(select(ExemptionRecord).where(
                ExemptionRecord.tenant_id == tenant.id, ExemptionRecord.indicator == "law_edu"))) is None

    run_db(body)
