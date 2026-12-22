"""서식 검증 (WO-10, X-05): a school's own 02 workbook against SettleOn, cell by cell, through POST /ieqas/form-check.

Ported from settleon-NRF tests/test_form_check.py (no LibreOffice needed: the workbook gets the formula results
Excel would cache). Run with IEQAS_TEST_DATABASE_URL set; each test is rolled back.
"""

from __future__ import annotations

import io
import warnings

import openpyxl
import pytest
from sqlalchemy import select

from api.services import ieqas_review
from api.services.ieqas_recalc import compute, load_data, load_ruleset
from ieqas.forms import template_path
from ieqas.tools.form_fill import auto_cells, cell_map, outcome_cells
from models import AuditLog
from tests import ieqas_sample as sample
from tests.test_ieqas_recalc_db import make_school, write
from tests.test_ieqas_screens_db import api

pytestmark = pytest.mark.db

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def school_workbook(session, tenant, *, cached: bool = True, track: str | None = None, edit=None) -> bytes:
    """What a school would upload: SettleOn's values typed in, and the formula results Excel would cache."""
    calc = await compute(session, tenant)
    data = await load_data(session, tenant, await load_ruleset(session, tenant))
    cells, _ = outcome_cells(tenant.track, calc.outcomes, year=2026, video30_text=data.video30_text)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        wb = openpyxl.load_workbook(template_path(track or tenant.track, 2026))
    if track is None:
        for (sheet, cell), value in cells.items():
            wb[sheet][cell] = float(value) if not isinstance(value, str | int) else value
        for indicator, stage, _, (sheet, auto), check in auto_cells(tenant.track, 2026):
            outcome = calc.outcomes[indicator]
            value = outcome.before if stage == "before" else outcome.after
            wb[sheet][auto] = float(value.ratio) if cached and value.ratio is not None else None
            if check:
                wb[check[0]][check[1]] = True if cached and value.ratio is not None else None
    if edit:
        edit(wb)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def sample_school(session, **kw):
    tenant = await make_school(session, **kw)
    await write(session, tenant, sample.sample_data())
    return tenant


async def check(client, content: bytes, name: str = "02_학교작성.xlsx", **form):
    return await client.post("/ieqas/form-check", files={"file": (name, content, XLSX)},
                             data={k: str(v).lower() for k, v in form.items()})


def test_matching_workbook_passes_and_is_audited(run_db) -> None:
    async def body(session):
        tenant = await sample_school(session)
        content = await school_workbook(session, tenant)
        async with api(session, tenant) as client:
            res = await check(client, content)
        assert res.status_code == 200, res.text
        report = res.json()
        bad = [r for r in report["rows"] if r["status"] != "match"]
        assert report["passed"], bad
        assert report["file_name"] == "02_학교작성.xlsx" and report["track"] == "monitoring"
        assert {"input", "review", "auto", "check"} <= {r["kind"] for r in report["rows"]}
        assert all("계산 결과" not in w for w in report["warnings"])
        assert "saved_reviews" not in report
        log = (await session.scalars(select(AuditLog).where(AuditLog.tenant_id == tenant.id,
                                                            AuditLog.action == "IEQAS_FORM_CHECK"))).one()
        assert log.meta["after"]["file_name"] == "02_학교작성.xlsx" and log.meta["after"]["passed"] is True
        assert await ieqas_review.load(session, tenant) == {}  # nothing stored without save_review

    run_db(body)


def test_differences_are_listed_by_cell(run_db) -> None:
    async def body(session):
        tenant = await sample_school(session)
        sheet, cells = cell_map("monitoring")["tuition"]
        input_cell = next(c for k, c in cells.items() if k.startswith("before.") and k.endswith(".c"))
        review_cell, check_cell = cells["before.review"], cells["before.check"]

        def edit(wb):
            wb[sheet][input_cell] = (wb[sheet][input_cell].value or 0) + 1  # one 천원 higher
            wb[sheet][review_cell] = 1.23  # 대학 검토 값 typed wrong
            wb[sheet][check_cell] = False

        content = await school_workbook(session, tenant, edit=edit)
        async with api(session, tenant) as client:
            report = (await check(client, content)).json()
        diffs = {r["cell"]: r for r in report["rows"] if r["status"] != "match"}
        assert set(diffs) == {f"{sheet}!{input_cell}", f"{sheet}!{review_cell}", f"{sheet}!{check_cell}"}
        assert diffs[f"{sheet}!{input_cell}"]["kind"] == "input"
        assert diffs[f"{sheet}!{review_cell}"]["school"] == "1.23"
        assert diffs[f"{sheet}!{review_cell}"]["stage"] == "before"
        assert report["passed"] is False and report["counts"]["diff"] == 3

    run_db(body)


def test_workbook_without_cached_results_is_flagged(run_db) -> None:
    async def body(session):
        tenant = await sample_school(session)
        content = await school_workbook(session, tenant, cached=False)
        async with api(session, tenant) as client:
            report = (await check(client, content)).json()
        assert report["counts"]["unknown"] > 0 and report["passed"] is False
        assert any("엑셀에서" in w for w in report["warnings"])

    run_db(body)


def test_wrong_track_or_not_excel_is_refused(run_db) -> None:
    async def body(session):
        tenant = await sample_school(session)
        other = await school_workbook(session, tenant, track="new")
        async with api(session, tenant) as client:
            res = await check(client, other)
            assert res.status_code == 422 and "02 서식이 아닙니다" in res.json()["detail"]
            res = await check(client, b"not a workbook")
            assert res.status_code == 422 and "열 수 없습니다" in res.json()["detail"]
            res = await check(client, b"%PDF", name="a.pdf")
            assert res.status_code == 422 and "xlsx" in res.json()["detail"]
        assert (await session.scalars(select(AuditLog).where(AuditLog.tenant_id == tenant.id,
                                                             AuditLog.action == "IEQAS_FORM_CHECK"))).all() == []

    run_db(body)


def test_save_review_stores_the_workbooks_review_values(run_db) -> None:
    async def body(session):
        tenant = await sample_school(session)
        sheet, cells = cell_map("monitoring")["tuition"]
        _, lang = cell_map("monitoring")["lang_new"]
        lang_sheet = cell_map("monitoring")["lang_new"][0]

        def edit(wb):
            wb[sheet][cells["before.review"]] = 12.34
            wb[sheet][cells["after.review"]] = None  # blank: leaves a stored value alone
            wb[lang_sheet][lang["after.review"]] = 1.234  # three decimals: refused, reported

        await ieqas_review.put(session, tenant, "tuition", "after", "55.5")
        content = await school_workbook(session, tenant, edit=edit)
        async with api(session, tenant) as client:
            res = await check(client, content, save_review=True)
        assert res.status_code == 200, res.text
        report = res.json()
        stored = await ieqas_review.load(session, tenant)
        assert stored[("tuition", "before")].value == ieqas_review.parse_value("12.34")
        assert stored[("tuition", "before")].source == "workbook"
        assert stored[("tuition", "after")].value == ieqas_review.parse_value("55.5")  # kept
        assert stored[("tuition", "after")].source == "manual"
        assert ("lang_new", "after") not in stored
        assert [e["cell"] for e in report["review_errors"]] == [f"{lang_sheet}!{lang['after.review']}"]
        assert report["saved_reviews"] == len([k for k in stored if stored[k].source == "workbook"])
        assert all(r.source == "workbook" for (ind, _), r in stored.items() if ind in ("law_edu", "lang_enrolled"))
        actions = [a.action for a in (await session.scalars(select(AuditLog).where(
            AuditLog.tenant_id == tenant.id))).all()]
        assert "IEQAS_REVIEW_VALUE" in actions and "IEQAS_FORM_CHECK" in actions

    run_db(body)
