"""서식 검증 (WO-10, X-05): read a school's own filled 02 workbook and compare it with SettleOn, cell by cell.

Ported from settleon-NRF ``app/tools/form_check.py``. Compared per indicator and stage (소명 전·후):

- 집계값: the input cells (등록금 1)~6), 법령교육 재학생 수 and 참여학생수 per program, 언어 n·d, 중도탈락 values,
  단순동영상 Y/N);
- 대학 검토 값: the value the school typed;
- 재단 양식 값: the template formula's result, as Excel saved it;
- TRUE 여부: the template's own check of 재단 양식 값 against 대학 검토 값.

The workbook must have been saved by Excel (or LibreOffice) so formula results are cached; openpyxl never
calculates. The file is read in memory and not stored. With ``save_review`` the 대학 검토 값 cells found in the
file are stored as the school's review values (source ``workbook``, decision #82); nothing is recalculated,
because review values are not inputs.
"""

from __future__ import annotations

import io
import re
import warnings
import zipfile
from dataclasses import asdict, dataclass
from decimal import Decimal
from functools import lru_cache

import openpyxl
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import eval_year_for
from api.services import ieqas_review as review
from api.services.ieqas_recalc import context_for, load_data, load_ruleset
from ieqas.calc.verdict import LABELS
from ieqas.forms import template_path
from ieqas.pipeline import calculate
from ieqas.tools.form_fill import as_number, cell_map, outcome_cells, shift_row
from models import Tenant

KINDS = {"input": "집계값", "review": "대학 검토 값", "auto": "재단 양식 값", "check": "TRUE 여부"}
STAGES = {"before": "소명 전", "after": "소명 후", "input": "입력"}
TRACK_LABELS = {"new": "신규 인증", "monitoring": "모니터링", "survey": "실태조사"}
SKIP_FIELDS = {"basis_option", "rule_text", "sum", "program_last", "program_first"}
RATE_FIELDS = {"rate"}
MAX_BYTES = 20 * 1024 * 1024
EXTENSIONS = (".xlsx", ".xlsm")


class FormCheckError(ValueError):
    pass


@dataclass
class CellCheck:
    indicator: str
    indicator_label: str
    stage: str
    kind: str
    label: str
    cell: str
    settleon: str | None
    school: str | None
    status: str  # match | diff | missing (SettleOn has no value) | unknown (no cached value in the file)
    note: str = ""


def _fmt(value) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    number = value if isinstance(value, Decimal) else as_number(value)
    if number is not None:
        return format(number.normalize(), "f") if number == number.to_integral() else format(number, "f")
    return str(value).strip()


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _value_at(ws, col: str, row: int):
    """A cell's value, or the value of the merged block it sits in."""
    coord = f"{col}{row}"
    for rng in ws.merged_cells.ranges:
        if coord in rng:
            return ws.cell(rng.min_row, rng.min_col).value
    return ws[coord].value


@lru_cache(maxsize=8)
def _headers(track: str, year: int) -> dict[tuple[str, str], str]:
    """The header text above each mapped cell in the blank template (e.g. '2) 외국인 유학생 등록금 납입총액').

    Sub-columns such as '1-1) 학위과정' get their group header in front ('TOPIK 3급 이상 … · 1-1) 학위과정').
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        wb = openpyxl.load_workbook(template_path(track, year))
    out = {}
    for sheet, cells in cell_map(track, year).values():
        ws = wb[sheet]
        for cell in cells.values():
            if not re.fullmatch(r"[A-Z]+\d+", str(cell)):
                continue
            col, row = re.fullmatch(r"([A-Z]+)(\d+)", cell).groups()
            found: list[str] = []
            for r in range(int(row) - 1, max(int(row) - 4, 0), -1):
                value = _value_at(ws, col, r)
                if isinstance(value, str) and value.strip() and not value.startswith("=") and \
                        _clean(value) not in found:
                    found.append(_clean(value))
                if len(found) == 2:
                    break
            if not found:
                continue
            label = found[0]
            if re.match(r"\d+-\d+\)", label) and len(found) > 1:
                group = re.sub(r"^\([^)]*\)\s*", "", found[1]).split("(")[0].strip()
                group = group if len(group) <= 30 else group[:29] + "…"
                label = f"{group} · {label}"
            out[(sheet, cell)] = label
    return out


def _open(content: bytes):
    if len(content) > MAX_BYTES:
        raise FormCheckError(f"서식 파일은 {MAX_BYTES // (1024 * 1024)}MB까지 올릴 수 있습니다")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            return openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=False)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as exc:
        raise FormCheckError("엑셀(xlsx) 파일을 열 수 없습니다. 02 서식을 엑셀에서 저장한 파일을 올려 주세요") from exc


def _is_blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _number(value) -> Decimal | None:
    if isinstance(value, str):
        try:
            return Decimal(value.strip().replace(",", ""))
        except ArithmeticError:
            return None
    return as_number(value)


def _program_name(value) -> str:
    return _clean(str(value)) if not _is_blank(value) else ""


async def check_workbook(session: AsyncSession, tenant: Tenant, content: bytes, *, save_review: bool = False,
                         user=None) -> dict:
    """The cell-by-cell report. With ``save_review``, also store the file's 대학 검토 값 (``saved_reviews``)."""
    track, year = tenant.track, eval_year_for(tenant)
    if not template_path(track, year).exists():
        raise FormCheckError(f"평가연도 {year} {TRACK_LABELS.get(track, track)} 트랙의 02 서식이 아직 없습니다")
    wb = _open(content)
    cmap = cell_map(track, year)
    missing = sorted({sheet for sheet, _ in cmap.values()} - set(wb.sheetnames))
    if missing:
        raise FormCheckError(f"이 학교({TRACK_LABELS.get(track, track)} 트랙)의 02 서식이 아닙니다. "
                             f"없는 시트: {', '.join(missing)}")

    rules = await load_ruleset(session, tenant)
    data = await load_data(session, tenant, rules)
    calc = calculate(data, context_for(tenant, rules))
    ours, warnings_ = outcome_cells(track, calc.outcomes, year=year, video30_text=data.video30_text)
    headers = _headers(track, year)
    rows: list[CellCheck] = []
    reviews: list[tuple[str, str, str, object]] = []  # (indicator, stage, cell, the school's value)
    cached_formulas = 0

    def add(indicator, stage, kind, label, sheet, cell, settleon, school, status, note=""):
        rows.append(CellCheck(indicator, LABELS.get(indicator, indicator), stage, kind, label, f"{sheet}!{cell}",
                              _fmt(settleon), _fmt(school), status, note))

    for indicator, (sheet, cells) in cmap.items():
        ws = wb[sheet]
        outcome = calc.outcomes.get(indicator)
        if outcome is None:
            continue
        for key, cell in cells.items():
            stage, _, field = key.partition(".")
            if stage == "roster" or field in SKIP_FIELDS or (stage == "input" and field != "exists"):
                continue
            theirs = ws[cell].value
            value = None if stage == "input" else (outcome.before if stage == "before" else outcome.after)
            has_value = value is not None and value.status != "missing_input"
            ratio = value.ratio if has_value else None
            label = headers.get((sheet, cell), field)

            if field in ("auto", "check"):
                if theirs is not None:
                    cached_formulas += 1
                if ratio is None:
                    if not _is_blank(theirs) and field == "auto":
                        add(indicator, stage, field, label, sheet, cell, None, theirs, "missing",
                            "SettleOn에 산출할 데이터가 없습니다")
                    continue
                if theirs is None:
                    add(indicator, stage, field, label, sheet, cell, ratio if field == "auto" else True, None,
                        "unknown", "계산된 값이 없습니다. 엑셀에서 열어 저장한 파일을 올려 주세요")
                elif field == "auto":
                    ok = _number(theirs) == ratio
                    add(indicator, stage, field, label, sheet, cell, ratio, theirs, "match" if ok else "diff")
                else:
                    ok = theirs is True or (isinstance(theirs, str) and theirs.strip().upper() == "TRUE")
                    add(indicator, stage, field, label, sheet, cell, True, theirs, "match" if ok else "diff",
                        "" if ok else "재단 양식 값과 대학 검토 값이 다릅니다")
                continue

            if field == "program_name_first":
                _law_programs(rows, indicator, stage, sheet, ws, cells, value if has_value else None)
                continue

            settleon = ours.get((sheet, cell))
            if field == "exists":  # 단순동영상 30% 규정 Y/N
                if settleon is None and _is_blank(theirs):
                    continue
                a, b = str(settleon or "").strip().upper(), str(theirs or "").strip().upper()
                status = "missing" if settleon is None else ("match" if a == b else "diff")
                add(indicator, stage, "input", label, sheet, cell, settleon, theirs, status)
                continue

            if field == "review":
                if not _is_blank(theirs):
                    reviews.append((indicator, stage, f"{sheet}!{cell}", theirs))
                if ratio is None and _is_blank(theirs):
                    continue
                if ratio is None:
                    add(indicator, stage, "review", label, sheet, cell, None, theirs, "missing",
                        "SettleOn에 산출할 데이터가 없습니다")
                elif _is_blank(theirs):
                    add(indicator, stage, "review", label, sheet, cell, ratio, None, "diff",
                        "대학 검토 값이 비어 있습니다")
                else:
                    ok = _number(theirs) == ratio
                    add(indicator, stage, "review", label, sheet, cell, ratio, theirs, "match" if ok else "diff")
                continue

            # 집계값. Blank and 0 are the same for counts and money (the template formulas read blank as 0).
            if not has_value:
                if not _is_blank(theirs):
                    add(indicator, stage, "input", label, sheet, cell, None, theirs, "missing",
                        "SettleOn에 산출할 데이터가 없습니다")
                continue
            a, b = _number(settleon) if settleon is not None else None, _number(theirs)
            if field not in RATE_FIELDS:
                a, b = a or Decimal(0), b or Decimal(0)
            if a is None and b is None:
                continue
            add(indicator, stage, "input", label, sheet, cell, settleon, theirs, "match" if a == b else "diff",
                "" if b is not None or _is_blank(theirs) else "숫자가 아닙니다")

    if not cached_formulas:
        warnings_.append("서식의 계산 결과가 저장되어 있지 않습니다. 엑셀에서 파일을 열어 저장한 뒤 다시 올려 주세요")
    counts = {s: sum(1 for r in rows if r.status == s) for s in ("match", "diff", "missing", "unknown")}
    report = {"track": track, "track_label": TRACK_LABELS.get(track, track), "eval_year": year,
              "passed": bool(rows) and counts["match"] == len(rows), "counts": counts, "warnings": warnings_,
              "kinds": KINDS, "stages": STAGES, "rows": [asdict(r) for r in rows]}
    if save_review:
        report["saved_reviews"], report["review_errors"] = await _save_reviews(session, tenant, reviews, user)
    return report


async def _save_reviews(session: AsyncSession, tenant: Tenant, reviews: list[tuple[str, str, str, object]],
                        user) -> tuple[int, list[dict]]:
    """Store the file's 대학 검토 값 (a blank cell leaves the stored value alone). Invalid values are reported."""
    saved, errors = 0, []
    for indicator, stage, cell, raw in reviews:
        if indicator not in review.INDICATORS or stage not in review.STAGES:
            continue
        number = _number(raw)
        if isinstance(raw, bool) or number is None:
            errors.append({"cell": cell, "indicator": indicator, "stage": stage, "value": _fmt(raw),
                           "message": "숫자가 아닙니다"})
            continue
        try:
            await review.put(session, tenant, indicator, stage, _fmt(number), user=user, source="workbook")
        except ValueError as exc:
            errors.append({"cell": cell, "indicator": indicator, "stage": stage, "value": _fmt(raw),
                           "message": str(exc)})
            continue
        saved += 1
    return saved, errors


def _law_programs(rows: list[CellCheck], indicator: str, stage: str, sheet: str, ws, cells: dict[str, str],
                  value) -> None:
    """법령교육 참여학생수 per program, matched by program name (the school may list them in another order)."""
    name_first, first, last = cells[f"{stage}.program_name_first"], cells[f"{stage}.program_first"], \
        cells[f"{stage}.program_last"]
    slots = int(re.sub(r"\D", "", last)) - int(re.sub(r"\D", "", first)) + 1
    theirs: dict[str, tuple[str, object]] = {}
    for i in range(slots):
        name = _program_name(ws[shift_row(name_first, i)].value)
        count_cell = shift_row(first, i)
        if name or not _is_blank(ws[count_cell].value):
            theirs[name or f"(이름 없음 {i + 1})"] = (count_cell, ws[count_cell].value)
    ours = {_program_name(p["name"]): p["count"] for p in (value.detail.get("programs", []) if value else [])}
    label = LABELS.get(indicator, indicator)
    for name in dict.fromkeys([*ours, *theirs]):
        cell, count = theirs.get(name, (None, None))
        mine = ours.get(name)
        if value is None:
            status, note = "missing", "SettleOn에 산출할 데이터가 없습니다"
        elif cell is None:
            status, note = "diff", "학교 서식에 없는 프로그램입니다"
        elif mine is None:
            status, note = "diff", "SettleOn에 없는 프로그램입니다"
        else:
            ok = (_number(count) or Decimal(0)) == Decimal(mine)
            status, note = ("match" if ok else "diff"), ""
        rows.append(CellCheck(indicator, label, stage, "input", f"참여학생수 · {name}",
                              f"{sheet}!{cell or first}", _fmt(mine), _fmt(count), status, note))
