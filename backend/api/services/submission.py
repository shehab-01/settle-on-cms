"""제출 파일 준비 (WO-31): the state of the files the 재단 takes besides the report, and the ones SettleOn can give.

별첨1 is the 재단's own 02 workbook, as it is or with SettleOn's values (``form_xlsx.py``). 별첨3 is a zip of the 소명 증빙 with its 목차; its files carry the 연번 of the
workbook's 명단 (``ieqas/reports/appendix.py``). 별첨2 and 우수사례 are the staff's work: only "준비했음" and "제출함" are kept, in
``report_inputs`` beside the texts of the report, per 평가연도 and track. The 별첨2 of the 신규인증 is a zip of the files of
정성 실적 자료 (``qualitative.proof_zip``). For the 우수사례 SettleOn makes the 표지 and a table of the values.
"""

from __future__ import annotations

import io
import tempfile
import zipfile
from dataclasses import astuple, dataclass
from typing import IO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.properties import PageSetupProperties
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from api.services import form_xlsx, qualitative, report_hwpx, years
from api.services.ieqas_recalc import context_for, load_data, load_ruleset
from api.services.report_hwpx import UNWRITABLE
from api.services.reports import ReportError, check_track, closing_of, ensure_settled
from ieqas.calc.verdict import LABELS
from ieqas.forms import original_name, template_path
from ieqas.pipeline import Calculation, calculate
from ieqas.reports.appendix import FOLDERS, Entry, claimants, lists_of, missing_evidence, numbered
from ieqas.reports import best_practice
from ieqas.reports.content import Report, ReportData, file_name, settings
from ieqas.reports.filled_form import FilledForm, filled_form
from ieqas.rules.loader import TRACK_KO
from models import ClaimEvidenceFile, ExemptionRecord, ReportInput, Tenant, User

CHECKS = {"evidence": "ready.evidence", "best_practice": "submitted.best_practice"}  # 별첨2 준비했음, 우수사례 제출함
VALUE_WIDTHS = (8, 30, 34, 40, 12, 40, 12, 22, 36)  # of best_practice.COLUMNS
INDEX_NAME = "00_증빙목차.xlsx"
INDEX_COLUMNS = (("연번", 8), ("지표", 20), ("학번", 16), ("소명 사유", 50), ("파일명", 60))


@dataclass
class _Year:
    """The track's results of the year being worked on, with the 명단 of the workbook."""

    calc: Calculation
    lists: dict[str, list[Entry]]
    form: FilledForm | None  # None while the 재단's workbook of the year is not here


SHEET_OF = {"1-1": "A-1", "2-2": "B-2", "2-3": "B-3"}  # 정성 지표 → its sheet of the 신규인증


def _empty_sheets(tenant: Tenant, missing: dict[str, int]) -> list[str]:
    if not missing:
        return []
    where = ("정성 실적 자료에서 입력하세요" if tenant.track == "new"
             else "대학 기준 설정의 신청 트랙이 신규 인증이면 정성 실적 자료에서 입력할 수 있습니다")
    return [f"{', '.join(f'{SHEET_OF[code]} 시트 {n}군데' for code, n in missing.items())}가 비어 있습니다. {where}"]


async def _load(session: AsyncSession, tenant: Tenant, track: str) -> _Year:
    rules = await load_ruleset(session, tenant, track)
    data, ctx = await load_data(session, tenant, rules), context_for(tenant, rules, track)
    calc = calculate(data, ctx)
    lists = lists_of(calc.outcomes)
    if not _form_name(tenant, track):
        return _Year(calc, lists, None)
    typed, missing = await qualitative.typed_tables(session, tenant) if track == "new" else ({}, {})
    form = filled_form(track, tenant.eval_year, tenant.name, lists, calc.outcomes, data, ctx, typed)
    form.warnings += _empty_sheets(tenant, missing)
    return _Year(calc, lists, form)


async def _files(session: AsyncSession, tenant: Tenant) -> dict[tuple[str, str], list[ClaimEvidenceFile]]:
    """The attached files (without their content) by indicator and 학번."""
    out: dict[tuple[str, str], list[ClaimEvidenceFile]] = {}
    for f in await session.scalars(select(ClaimEvidenceFile).where(ClaimEvidenceFile.tenant_id == tenant.id)
                                   .order_by(ClaimEvidenceFile.created_at, ClaimEvidenceFile.id)):
        out.setdefault((f.indicator, f.student_no), []).append(f)
    return out


async def _checks(session: AsyncSession, tenant: Tenant, track: str) -> dict[str, bool]:
    saved = {r.field: r.value for r in await session.scalars(select(ReportInput).where(
        ReportInput.tenant_id == tenant.id, ReportInput.track == track))}
    return {name: saved.get(field) == "Y" for name, field in CHECKS.items()}


def _form_name(tenant: Tenant, track: str) -> str | None:
    """None while the year has no form."""
    year = tenant.eval_year
    return original_name(TRACK_KO[track], year) if template_path(track, year).exists() else None


def form_of(tenant: Tenant, track: str) -> tuple[str, bytes] | None:
    """The 재단's blank workbook of the 평가연도, byte for byte."""
    name = _form_name(tenant, check_track(track))
    return (name, template_path(track, tenant.eval_year).read_bytes()) if name else None


def _about(session: AsyncSession, tenant: Tenant, track: str, rules=None, inputs: dict | None = None) -> ReportData:
    """The school and the year, without values."""
    return ReportData(track=track, year=tenant.eval_year, school=tenant.name, campus=tenant.campus,
                      rules=rules, outcomes={}, inputs=inputs or {}, draft=years.on_draft(session))


def _name(session: AsyncSession, tenant: Tenant, track: str, kind: str) -> str:
    return file_name(_about(session, tenant, track), kind)


async def filled(session: AsyncSession, tenant: Tenant, track: str) -> tuple[str, bytes, dict] | None:
    """The 재단's workbook with SettleOn's values: (file name, content, rows per 명단). It has to say what the report
    says, so it waits for the same items."""
    check_track(track)
    year = await _load(session, tenant, track)
    if year.form is None:
        return None
    await ensure_settled(session, tenant, year.calc, "값을 채운 엑셀을 받을")
    content = await run_in_threadpool(form_xlsx.write, template_path(track, tenant.eval_year), year.form)
    return _name(session, tenant, track, "workbook"), content, {r.indicator: len(r.rows) for r in year.form.rosters}


def _form_notes(tenant: Tenant, track: str, form: FilledForm) -> list[str]:
    """What SettleOn did to the 재단's form; what the staff still have to write is in form_warnings."""
    template = template_path(track, tenant.eval_year)
    added = [f"{LABELS[r.indicator]} {n}행" for r in form.rosters if (n := form_xlsx.added_rows(template, r))]
    return ([f"명단이 양식의 칸보다 많아 표 아래에 행을 추가합니다: {', '.join(added)}"] if added else [])


async def overview(session: AsyncSession, tenant: Tenant, track: str) -> dict:
    check_track(track)
    year, files = await _load(session, tenant, track), await _files(session, tenant)
    lists = year.lists
    total = attached = missing = 0
    for key, entries in lists.items():
        people = claimants(entries)
        total += len(people)
        attached += sum(1 for e in people if (key, e.student_no) in files)
        missing += len(missing_evidence(entries))
    return {
        "track": track, "year": tenant.eval_year,
        "form": _form_name(tenant, track),
        "filled_form": _name(session, tenant, track, "workbook"),
        "form_notes": _form_notes(tenant, track, year.form) if year.form else [],
        "form_warnings": year.form.warnings if year.form else [],
        "evidence_zip": _name(session, tenant, track, "evidence_zip"),
        # attached: with a file here; missing: the 마감 점검's. The rest need none, or gave an ID of their own system
        "claims": {"total": total, "attached": attached, "missing": missing,
                   "folders": list(dict.fromkeys(FOLDERS[k].split("/")[0] for k in lists))},
        "checks": await _checks(session, tenant, track),
        "best_practice": {"cover": _name(session, tenant, track, "best_practice_cover"),
                          "values": _name(session, tenant, track, "best_practice_values")},
    }


async def best_practice_cover(session: AsyncSession, tenant: Tenant, track: str, name_open: bool) -> tuple[str, bytes]:
    """The 표지 of the 우수사례 보고서, the 재단's own page. ``name_open``: 학교실명 공개."""
    mark = "open" if name_open else "closed"
    data = _about(session, tenant, check_track(track), await load_ruleset(session, tenant, track),
                  {f"mark.{mark}": settings()["best_practice"][mark]})
    name = file_name(data, "best_practice_cover")
    return name, await run_in_threadpool(report_hwpx.write, Report(data), name.removesuffix(".hwpx"), "best_practice")


async def best_practice_values(session: AsyncSession, tenant: Tenant, track: str) -> tuple[str, bytes]:
    """The values to write the 우수사례 from, for the whole school. Open items do not stop it: it is not submitted."""
    check_track(track)
    rules = await load_ruleset(session, tenant, track)
    ctx = context_for(tenant, rules, track)
    found = best_practice.rows(calculate(await load_data(session, tenant, rules), ctx).outcomes, ctx)
    period = best_practice.period_of_form(tenant.eval_year)
    lines = [
        f"{tenant.eval_year}년 우수사례 보고서 근거 자료 · {tenant.name} ({TRACK_KO[track]})",
        f"우수사례 대상 기간: {period} (지표 상황에 따라 조정 가능)" if period
        else f"우수사례 대상 기간: {tenant.eval_year}년 재단 서식에서 확인하세요.",
        "아래 값은 평가 지표의 값입니다. 지표마다 산출 기간이 우수사례 대상 기간과 다를 수 있습니다.",
        "마감한 값입니다." if await closing_of(session, tenant) else "마감 전 값입니다. 보고서와 같은 값인지 마감 뒤에 다시 확인하세요.",
    ]
    return _name(session, tenant, track, "best_practice_values"), await run_in_threadpool(_values_table, lines, found)


def _values_table(lines: list[str], found: list[best_practice.Row]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "우수사례 근거자료"
    for r, line in enumerate(lines, 1):
        _put(ws.cell(r, 1), line)
    ws["A1"].font = Font(bold=True, size=14)
    top, thin = len(lines) + 2, Side(style="thin", color="999999")
    for r, row in enumerate([best_practice.COLUMNS, *(astuple(f) for f in found)], top):
        for col, (value, width) in enumerate(zip(row, VALUE_WIDTHS, strict=True), 1):
            cell = ws.cell(r, col)
            _put(cell, value)
            cell.border = Border(thin, thin, thin, thin)
            cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center" if width < 14 else None)
            ws.column_dimensions[cell.column_letter].width = width
            if r == top:
                cell.font, cell.fill = Font(bold=True), PatternFill("solid", "DDEBF7")
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    return _saved(wb)


async def proof_zip(session: AsyncSession, tenant: Tenant, track: str) -> tuple[str, IO[bytes], dict]:
    if check_track(track) != "new":
        raise ReportError("정성 증빙 묶음은 신규 인증에만 있습니다")
    try:
        return await qualitative.proof_zip(session, tenant)
    except qualitative.QualitativeError as exc:
        raise ReportError(str(exc)) from exc


async def save_checks(session: AsyncSession, tenant: Tenant, track: str, checks: dict[str, bool], user: User) -> dict:
    check_track(track)
    for name, ready in checks.items():
        if name not in CHECKS:
            raise ReportError(f"없는 항목입니다: {name}")
        row = {"value": "Y" if ready else "", "updated_by": user.id}
        await session.execute(pg_insert(ReportInput).values(
            tenant_id=tenant.id, eval_year=tenant.eval_year, track=track, field=CHECKS[name], **row,
        ).on_conflict_do_update(constraint="uq_report_input", set_={**row, "updated_at": func.now()}))
    return await _checks(session, tenant, track)


async def evidence_zip(session: AsyncSession, tenant: Tenant, track: str) -> tuple[str, IO[bytes], dict]:
    """(file name, the zip in a temporary file, what is in it). One 증빙 is held in memory at a time."""
    check_track(track)
    lists, files = (await _load(session, tenant, track)).lists, await _files(session, tenant)
    if not any(claimants(entries) for entries in lists.values()):
        raise ReportError("소명이 없어 묶을 증빙이 없습니다")
    refs = {(r.indicator, r.student_no): r.evidence_ref for r in await session.scalars(
        select(ExemptionRecord).where(ExemptionRecord.tenant_id == tenant.id))}
    out = tempfile.TemporaryFile()  # noqa: SIM115 — the response closes it
    try:
        index, count = [], 0
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as made:
            for key, entries in lists.items():
                taken: set[str] = set()
                for e in claimants(entries):
                    row = (e.seq, LABELS.get(key, key), e.student_no, e.reason)
                    found = files.get((key, e.student_no), [])
                    for f in found:
                        name = f"{FOLDERS[key]}/{numbered(e.seq, f.file_name, taken)}"
                        content = await session.scalar(select(ClaimEvidenceFile.content).where(
                            ClaimEvidenceFile.id == f.id, ClaimEvidenceFile.tenant_id == tenant.id))
                        how = zipfile.ZIP_STORED if name.lower().endswith(qualitative.COMPRESSED) else zipfile.ZIP_DEFLATED
                        await run_in_threadpool(made.writestr, name, content, how)
                        index.append((*row, name))
                        count += 1
                    if not found:
                        ref = refs.get((key, e.student_no))
                        index.append((*row, f"(파일 없음 · 증빙 ID {ref})" if ref else "(파일 없음)"))
            made.writestr(INDEX_NAME, _index(index))
        out.seek(0)
    except BaseException:
        out.close()
        raise
    return _name(session, tenant, track, "evidence_zip"), out, {"files": count, "claims": len({(r[1], r[2]) for r in index})}


def _index(rows: list[tuple]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "증빙목차"
    for col, (title, width) in enumerate(INDEX_COLUMNS, 1):
        ws.cell(1, col, title).font = Font(bold=True)
        ws.column_dimensions[ws.cell(1, col).column_letter].width = width
    for r, row in enumerate(rows, 2):
        for col, value in enumerate(row, 1):
            cell = ws.cell(r, col)
            if isinstance(value, str):
                _put(cell, value)
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            else:
                cell.value = value
    ws.freeze_panes = "A2"
    return _saved(wb)


def _put(cell, text: str) -> None:
    cell.value = UNWRITABLE.sub("", text)
    cell.data_type = "s"  # a memo or a name that begins with "=" is not a formula


def _saved(wb: Workbook) -> bytes:
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
