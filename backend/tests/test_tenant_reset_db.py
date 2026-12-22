"""The protected data reset (WO §7 위험 구역, WO-13): 재인증, automatic backup, audit logs kept (Phase 7).

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from api.security import hash_password
from api.services import ieqas_recalc
from models import (
    AuditLog,
    ClaimEvidenceFile,
    DeptFieldMap,
    DisclosureEvidenceFile,
    ExemptionRecord,
    IndicatorResult,
    LawEducationSession,
    ReviewValue,
    Student,
    TenantBackup,
    TuitionRecord,
    VerdictResult,
)
from tests import ieqas_sample as sample
from tests.test_ieqas_recalc_db import make_school, rich_data, write

pytestmark = pytest.mark.db

PASSWORD = "correct horse 7"


@asynccontextmanager
async def api(session, tenant, *, role: str = "admin"):
    import httpx

    from api.deps import get_current_tenant_id, require_active
    from database import get_db
    from main import app

    user = SimpleNamespace(id=None, tenant_id=tenant.id, role=role, password_hash=hash_password(PASSWORD))

    async def db():
        yield session

    app.dependency_overrides[get_db] = db
    app.dependency_overrides[get_current_tenant_id] = lambda: tenant.id
    app.dependency_overrides[require_active] = lambda: user  # require_tenant_admin runs for real on top
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            yield client
    finally:
        app.dependency_overrides.clear()


async def school_with_everything(session):
    tenant = await make_school(session)
    data = rich_data()  # students, forms, 소명, 증빙 files, 공시, attendance, 불법체류
    await write(session, tenant, data)
    await ieqas_recalc.recalculate(session, tenant)  # results of the current 평가연도 + verdict
    t = {"tenant_id": tenant.id}
    session.add(IndicatorResult(**t, indicator_code="DROPOUT_RATE", eval_year=2024, calculated_value=1))  # 인증이력
    session.add(DeptFieldMap(**t, department="경영학과", field_group="인문사회"))
    session.add(ReviewValue(**t, eval_year=2026, indicator="tuition", stage="before", value=1))
    session.add(DisclosureEvidenceFile(**t, indicator="dropout", base_year=2025, file_name="a.pdf",
                                       content_type="application/pdf", size_bytes=3, sha256="x" * 64, content=b"abc"))
    session.add(AuditLog(**t, action="TENANT_CONFIG_UPDATE", meta={"summary": "earlier change"}))
    await session.flush()
    return tenant, data


async def count(session, model, tenant, *where) -> int:
    return await session.scalar(select(func.count()).select_from(model).where(model.tenant_id == tenant.id, *where))


def test_reset_needs_the_password_the_word_and_an_admin(run_db) -> None:
    async def body(session):
        tenant, _ = await school_with_everything(session)
        students = await count(session, Student, tenant)
        async with api(session, tenant) as client:
            r = await client.post("/admin/reset", json={"password": "wrong", "confirm": "초기화"})
            assert r.status_code == 403 and "비밀번호" in r.json()["detail"]
            r = await client.post("/admin/reset", json={"password": PASSWORD, "confirm": "reset"})
            assert r.status_code == 400
            assert (await client.post("/admin/reset", params={"confirm": "yes"})).status_code == 422  # old call
        async with api(session, tenant, role="member") as client:
            assert (await client.post("/admin/reset", json={"password": PASSWORD, "confirm": "초기화"})
                    ).status_code == 403
            assert (await client.get("/admin/reset/preview")).status_code == 403
            assert (await client.get("/admin/backups")).status_code == 403
        assert await count(session, Student, tenant) == students > 0
        assert await count(session, TenantBackup, tenant) == 0

    run_db(body)


def test_reset_backs_up_deletes_and_keeps_what_it_should(run_db) -> None:
    async def body(session):
        tenant, data = await school_with_everything(session)
        async with api(session, tenant) as client:
            preview = (await client.get("/admin/reset/preview")).json()
            assert preview["counts"]["students"] == sample.N and preview["backups"] == []
            expected = preview["counts"]

            r = await client.post("/admin/reset", json={"password": PASSWORD, "confirm": " 초기화 "})
            assert r.status_code == 200, r.text
            out = r.json()
            assert out["deleted"] == expected and out["backup"]["rows"] == sum(expected.values())

            # deleted: the forms and everything entered or computed from them
            for model in (Student, TuitionRecord, LawEducationSession, ExemptionRecord, ClaimEvidenceFile,
                          DisclosureEvidenceFile, ReviewValue):
                assert await count(session, model, tenant) == 0, model.__tablename__
            # the reset recalculates: this year's results now say there is no data
            verdict = await session.scalar(select(VerdictResult).where(VerdictResult.tenant_id == tenant.id))
            assert out["ieqas"]["ok"] and verdict.verdict == "incomplete"
            values = (await session.scalars(select(IndicatorResult.calculated_value).where(
                IndicatorResult.tenant_id == tenant.id, IndicatorResult.eval_year >= 2026,
                IndicatorResult.indicator_code != "ILLEGAL_STAY"))).all()
            assert values and all(v is None for v in values)
            # kept: 인증이력, settings, audit logs (plus the reset's own)
            assert await count(session, IndicatorResult, tenant, IndicatorResult.eval_year == 2024) == 1
            assert await count(session, DeptFieldMap, tenant) == 1
            await session.refresh(tenant)
            assert tenant.enrolled_foreign_count == sample.SETTINGS["enrolled_foreign_count"]
            actions = set((await session.scalars(select(AuditLog.action).where(AuditLog.tenant_id == tenant.id))).all())
            assert {"TENANT_CONFIG_UPDATE", "TENANT_DATA_RESET"} <= actions
            audit = await session.scalar(select(AuditLog).where(AuditLog.tenant_id == tenant.id,
                                                                AuditLog.action == "TENANT_DATA_RESET"))
            assert audit.meta["before"]["rows"]["students"] == sample.N and audit.meta["backup_id"] == out["backup"]["id"]

            # the backup holds every deleted row, files included
            [listed] = (await client.get("/admin/backups")).json()
            assert listed["id"] == out["backup"]["id"]
            down = await client.get(f"/admin/backups/{listed['id']}")
            assert down.status_code == 200 and down.headers["content-type"] == "application/gzip"
            assert hashlib.sha256(down.content).hexdigest() == listed["sha256"]
            doc = json.loads(gzip.decompress(down.content))
            assert doc["format"] == "settleon-tenant-backup/1"
            assert {r["student_no"] for r in doc["tables"]["students"]} == set(data.students)
            assert {k: len(v) for k, v in doc["tables"].items()} == expected
            files = {r["file_name"]: r for r in doc["tables"]["disclosure_evidence_files"]}
            assert base64.b64decode(files["a.pdf"]["content"]["$base64"]) == b"abc"
            assert doc["tables"]["indicator_results"] and all(r["eval_year"] >= 2026
                                                              for r in doc["tables"]["indicator_results"])
            assert await count(session, AuditLog, tenant, AuditLog.action == "TENANT_BACKUP_DOWNLOAD") == 1
            assert (await client.get("/admin/backups/not-a-uuid")).status_code == 404

            # the audit screen labels the entries and shows 변경 전·후 (WO-14)
            log = {r["code"]: r for r in (await client.get("/operations/audit")).json()}
            reset = log["TENANT_DATA_RESET"]
            assert reset["action"] == "데이터 초기화" and reset["target"].startswith("데이터 초기화:")
            assert reset["before"]["rows"]["students"] == sample.N and reset["after"]["rows"]["students"] == 0
            assert log["TENANT_BACKUP_DOWNLOAD"]["action"] == "초기화 백업 내려받기"

    run_db(body)
