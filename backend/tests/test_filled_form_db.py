"""별첨1 with SettleOn's values (WO-31; ieqas/reports/filled_form.py, api/services/form_xlsx.py): the 재단's workbook keeps
everything it had, its formulas agree with SettleOn, and its 명단 carry the numbers of the 증빙.

Run with IEQAS_TEST_DATABASE_URL set to a database migrated to head; each test is rolled back.
"""

from __future__ import annotations

import dataclasses
import re
import warnings
import zipfile
from datetime import date, datetime
from io import BytesIO

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from api.services import form_xlsx, ieqas_recalc, submission
from ieqas.forms import template_path
from ieqas.reports.appendix import claimants, lists_of
from ieqas.reports.filled_form import FilledForm, Roster
from ieqas.tools import libreoffice
from ieqas.tools.form_fill import auto_cells, cell_map
from models import AuditLog, ExemptionRecord
from tests.test_year_closing_db import closable
from tests.test_year_view_db import client_of, full_school

pytestmark = pytest.mark.db
TRACKS = ("new", "monitoring", "survey")
EDITED = re.compile(r"xl/(workbook|styles|sharedStrings|worksheets/sheet\d+)\.xml")


def book(content: bytes, **kwargs):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        return load_workbook(BytesIO(content), **kwargs)


async def settled(session):
    tenant, _ = await closable(session)
    tenant.video30_rule_exists = True  # else the 실태조사 has a 확정 불가 지표
    await session.flush()
    return tenant


async def get(client, track) -> bytes:
    r = await client.get(f"/ieqas/submission/{track}/filled")
    assert r.status_code == 200, r.text
    return r.content


def test_the_form_keeps_everything_it_had(run_db) -> None:
    async def body(session):
        tenant = await settled(session)
        async with client_of(session, tenant) as client:
            for track in TRACKS:
                content = await get(client, track)
                was, now = zipfile.ZipFile(template_path(track, 2026)), zipfile.ZipFile(BytesIO(content))
                assert now.namelist() == was.namelist() and now.testzip() is None
                for name in was.namelist():  # drawings, comments, print settings: byte for byte
                    assert EDITED.fullmatch(name) or now.read(name) == was.read(name), name
                old, new = book(template_path(track, 2026).read_bytes()), book(content)
                for a, b in zip(old, new, strict=True):
                    assert a.merged_cells.ranges == b.merged_cells.ranges
                    assert [(d.sqref, d.formula1) for d in a.data_validations.dataValidation] == [
                        (d.sqref, d.formula1) for d in b.data_validations.dataValidation]
                    texts = {c.coordinate: c.value for row in a.iter_rows() for c in row if isinstance(c.value, str)}
                    changed = {k for k, v in texts.items() if b[k].value != v}
                    assert changed <= {"I36"}, (a.title, changed)  # the 법령 sheet's second 예시 of 주요내용
                    assert {k: c.comment.text for k, c in a._cells.items() if c.comment} == {
                        k: c.comment.text for k, c in b._cells.items() if c.comment}
                sheet, cells = cell_map("survey")["video30"]
                if track == "survey":
                    assert new[sheet][cells["input.exists"]].value is None  # the staff write this sheet
            log = (await session.scalars(select(AuditLog).where(
                AuditLog.tenant_id == tenant.id, AuditLog.action == "FILLED_FORM_DOWNLOAD"))).all()
            assert len(log) == len(TRACKS)
    run_db(body)


def test_the_lists_carry_the_numbers_of_the_evidence(run_db) -> None:
    async def body(session):
        tenant = await settled(session)
        async with client_of(session, tenant) as client:
            for track in TRACKS:
                lists = lists_of((await ieqas_recalc.compute(session, tenant, track)).outcomes)
                content = await get(client, track)
                wb, form = book(content), (await submission._load(session, tenant, track)).form
                for roster in form.rosters:
                    ws, entries = wb[roster.sheet], lists[roster.indicator]
                    head = {re.sub(r"^\d+\)\s*|\s", "", str(ws[f"{c}{cell_map(track)[roster.indicator][1]['roster.header_row']}"].value)):
                            c for c in roster.columns}
                    no, note = head["학번"], next((c for h, c in head.items() if h.startswith("비고")), None)
                    for e in entries:
                        row = roster.first + e.seq - 1
                        assert ws[f"B{row}"].value == e.seq and str(ws[f"{no}{row}"].value) == e.student_no
                        if note:
                            assert str(ws[f"{note}{row}"].value or "").startswith("소명자") == e.claim
                    assert ws[f"B{roster.first + len(entries)}"].value is None
                    assert claimants(entries) or roster.indicator
                    if roster.indicator != "dropout":  # the 예시 row stays, above the list
                        assert ws[f"A{roster.first - 1}"].value == "예시"
                tuition = next(r for r in form.rosters if r.indicator == "tuition")
                ws = wb[tuition.sheet]
                rows = [[ws[f"{c}{tuition.first + i}"].value for c in "CFGHJ"] for i in range(len(tuition.rows))]
                assert all(isinstance(r[2], datetime | date) for r in rows if r[2] is not None)
                assert ws[f"G{tuition.first}"].number_format.replace("\\", "") == "yyyy-mm-dd"  # on a PC of any language
                at = cell_map(track)["tuition"][1]
                for stage, taken in (("before", [r for r in rows if not r[4] or "소명자" not in r[4]]), ("after", rows)):
                    # 명단 in won, the value cells in 천원 without the last three digits
                    assert sum(r[1] for r in taken) // 1000 == ws[at[f"{stage}.c"]].value
                    assert sum(r[3] for r in taken) // 1000 == ws[at[f"{stage}.d"]].value
    run_db(body)


def test_the_file_passes_our_own_form_check(run_db) -> None:
    async def body(session):
        tenant = await settled(session)
        async with client_of(session, tenant) as client:
            content = await get(client, "monitoring")
            r = await client.post("/ieqas/form-check", files={"file": ("02.xlsx", content)}, data={"store": "false"})
            assert r.status_code == 200, r.text
            assert r.json()["passed"], [x for x in r.json()["rows"] if x["status"] != "match"]
    run_db(body)


@pytest.mark.skipif(libreoffice.find_soffice() is None, reason="LibreOffice is not installed")
def test_the_formulas_say_true_after_recalculation(run_db, tmp_path) -> None:
    async def body(session):
        tenant = await settled(session)
        async with client_of(session, tenant) as client:
            files = []
            for track in TRACKS:
                files.append(tmp_path / f"{track}.xlsx")
                files[-1].write_bytes(await get(client, track))
            for track, path, done in zip(TRACKS, files, libreoffice.recalculate(files, tmp_path / "out"), strict=True):
                cached, fresh = book(path.read_bytes(), data_only=True), book(done.read_bytes(), data_only=True)
                checks = auto_cells(track)
                assert len(checks) == 8
                for indicator, stage, _, (sheet, auto), check in checks:
                    assert fresh[check[0]][check[1]].value is True, (track, indicator, stage)
                    assert cached[check[0]][check[1]].value is True
                    assert cached[sheet][auto].value == fresh[sheet][auto].value
    run_db(body)


def test_an_empty_term_of_a_dropout_claimant_is_a_warning(run_db) -> None:
    async def body(session):
        tenant = await settled(session)
        async with client_of(session, tenant) as client:
            async def overview(track="monitoring"):
                return (await client.get("/ieqas/submission", params={"track": track})).json()

            [gone] = (await overview())["form_warnings"]
            assert "양식 1" in gone and "X99" in gone
            claims = (await session.scalars(select(ExemptionRecord).where(
                ExemptionRecord.tenant_id == tenant.id, ExemptionRecord.indicator == "dropout"))).all()
            listed = {e.student_no for e in lists_of((await ieqas_recalc.compute(session, tenant, "monitoring")).outcomes)["dropout"]}
            for c in claims:
                c.term = None
            await session.flush()
            [_, text] = (await overview())["form_warnings"]
            assert f"연도/학기가 없는 {len(listed)}명" in text and all(no in text for no in listed) and listed
            assert (await overview("survey"))["form_warnings"] == []  # no 중도탈락 there
    run_db(body)


def test_it_waits_for_the_items_the_report_waits_for(run_db) -> None:
    async def body(session):
        tenant = await full_school(session)
        async with client_of(session, tenant) as client:
            r = await client.get("/ieqas/submission/monitoring/filled")
            assert r.status_code == 409 and "값을 채운 엑셀" in r.json()["detail"]
    run_db(body)


@pytest.mark.parametrize("track", TRACKS)
def test_a_longer_list_goes_on_at_the_bottom(track) -> None:
    template = template_path(track, 2026)
    old = book(template.read_bytes())
    form = FilledForm({}, {}, [], [])
    for key, columns in (("tuition", "BCDEFGHIJ"), ("law_edu", "BCDEFGHIJKL"), ("lang_new", "BCDEFGHIJKL"),
                         ("lang_enrolled", "BCDEFGHIJKLM")):
        sheet, cells = cell_map(track)[key]
        first = int(cells["roster.example_row"]) + 1
        form.rosters.append(Roster(key, sheet, first, columns, [
            (n, *(f"{c}{n}" for c in columns[1:-1]), date(2026, 3, 1)) for n in range(1, 301)]))
    new = book(form_xlsx.write(template, form))
    for r in form.rosters:
        a, b, end = old[r.sheet], new[r.sheet], r.first + 299
        own = form_xlsx.room(template, r.sheet, r.first, r.columns)
        assert 10 < own < 80 and form_xlsx.added_rows(template, r) == 300 - own
        assert [b[f"B{n}"].value for n in range(r.first, end + 1)] == list(range(1, 301))
        assert b[f"{r.columns[-1]}{end}"].value == datetime(2026, 3, 1) and b[f"B{end + 1}"].value is None
        for n in range(r.first + own, end + 1):  # every added cell has the lines of the table
            assert all(b[f"{c}{n}"].border.left.style or b[f"{c}{n}"].border.right.style for c in r.columns), n
            assert b.row_dimensions[n].height == pytest.approx(17.45)
        # 법령: the form's last row is open below; a row with a student is not
        assert all(b[f"{c}{n}"].border.bottom.style for c in r.columns for n in (r.first + own - 1, end))
        assert all(b[f"{c}{r.first}"].border.bottom.style for c in r.columns)
        beside = {c.coordinate: c.value for row in a.iter_rows(min_col=14) for c in row if c.value is not None}
        assert {k: b[k].value for k in beside} == beside  # the guide beside the list


def test_a_text_is_never_a_formula_and_a_number_keeps_its_zeros() -> None:
    from ieqas.reports.filled_form import _student_no

    assert _student_no("202400001") == 202400001 and _student_no("0024") == "0024" and _student_no("B24") == "B24"
    template = template_path("monitoring", 2026)
    sheet, cells = cell_map("monitoring")["tuition"]
    form = FilledForm({}, {}, [Roster("tuition", sheet, 31, "BCDEFGHIJ", [(1, *(["=1+1 <&\x07"] * 8))])], [])
    cell = book(form_xlsx.write(template, dataclasses.replace(form)))[sheet]["D31"]
    assert cell.value == "=1+1 <&" and cell.data_type == "s"
