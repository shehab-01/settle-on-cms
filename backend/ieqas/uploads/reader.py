"""Read an uploaded xlsx/csv into parsed rows: header detection by alias, cell parsing, row errors and warnings."""

from __future__ import annotations

import csv
import io
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ieqas.uploads.forms import FormSpec

HEADER_SCAN_ROWS = 40
_NUMBERING = re.compile(r"^\s*\d+\s*[).]\s*")
_HINT = re.compile(r"\((?:yyyy[^)]*|선택|필수|원|분|단위[^)]*)\)", re.IGNORECASE)
EXAMPLE_MARKERS = {"예시", "예)", "example"}
# Form (6): the old form called 고지액 '등록금납입액' (WO-13). Read it as 고지액 when no 고지액 column exists.
FALLBACK_COLUMNS = {("6", "billed_amount"): "legacy_paid"}


class UploadError(ValueError):
    """The whole file cannot be read (wrong format, missing required columns, too many rows)."""


@dataclass
class ParsedRow:
    row_no: int  # spreadsheet row number
    values: dict
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    part: str = ""  # wide layout: "From" or "To" (one spreadsheet row gives one row per semester)

    @property
    def label(self) -> str:
        return f"{self.row_no}행" + (f" ({self.part})" if self.part else "")


@dataclass
class ParsedFile:
    sheet: str | None
    header_row: int
    mapping: dict[str, int]
    ignored_headers: list[str]
    rows: list[ParsedRow]

    @property
    def error_count(self) -> int:
        return sum(1 for r in self.rows if r.errors)

    @property
    def warning_count(self) -> int:
        return sum(1 for r in self.rows if r.warnings and not r.errors)


def normalize_header(value) -> str:
    if value is None:
        return ""
    s = _NUMBERING.sub("", str(value))
    s = re.sub(r"[\s*]+", "", s)
    s = _HINT.sub("", s)
    return s.lower()


def _xlsx_tables(content: bytes) -> list[tuple[str, list[list]]]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        return [(ws.title, [list(r) for r in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]
    finally:
        wb.close()


def _csv_table(content: bytes) -> list[list]:
    for encoding in ("utf-8-sig", "cp949"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise UploadError("CSV 인코딩을 읽을 수 없습니다 (UTF-8 또는 CP949)")
    return [list(r) for r in csv.reader(io.StringIO(text))]


def _via_libreoffice(content: bytes, suffix: str) -> list[tuple[str, list[list]]]:
    from ieqas.tools.libreoffice import convert, find_soffice

    if find_soffice() is None:
        raise UploadError("이 파일을 열 수 없습니다. xlsx 또는 csv로 저장해 다시 올려 주세요")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"upload{suffix}"
        src.write_bytes(content)
        try:
            out = convert([src], Path(tmp) / "out", "csv:Text - txt - csv (StarCalc):44,34,76")
        except (RuntimeError, OSError, subprocess.SubprocessError) as exc:  # not a spreadsheet LibreOffice reads either
            raise UploadError("이 파일을 열 수 없습니다. xlsx 또는 csv로 저장해 다시 올려 주세요") from exc
        return [("csv", _csv_table(out[0].read_bytes()))]


def read_tables(content: bytes, file_name: str) -> list[tuple[str, list[list]]]:
    suffix = Path(file_name).suffix.lower()
    if suffix == ".csv":
        return [("csv", _csv_table(content))]
    if suffix in (".xlsx", ".xlsm"):
        try:
            return _xlsx_tables(content)
        except Exception:  # noqa: BLE001 - e.g. 대학알리미 files that openpyxl rejects
            return _via_libreoffice(content, suffix)
    if suffix == ".xls":
        return _via_libreoffice(content, suffix)
    raise UploadError("xlsx, xls 또는 csv 파일을 올려 주세요")


def map_headers(cells: list, spec: FormSpec) -> tuple[dict[str, int], list[str]]:
    mapping: dict[str, int] = {}
    ignored = []
    aliases = [(c.key, normalize_header(a)) for c in spec.columns for a in (c.aliases or (c.header,))]
    for idx, cell in enumerate(cells):
        h = normalize_header(cell)
        if not h:
            continue
        exact = [k for k, a in aliases if a == h and k not in mapping]
        if exact:
            mapping[exact[0]] = idx
            continue
        prefix = sorted(((len(a), k) for k, a in aliases if len(a) >= 2 and h.startswith(a) and k not in mapping),
                        reverse=True)
        if prefix:
            mapping[prefix[0][1]] = idx
        else:
            ignored.append(str(cell).strip())
    return mapping, ignored


def _required(spec: FormSpec, mapping: dict[str, int]) -> list[str]:
    missing = []
    for c in spec.columns:
        if not c.required or c.key in mapping:
            continue
        fallback = FALLBACK_COLUMNS.get((spec.code, c.key))
        if fallback and fallback in mapping:
            continue
        missing.append(c.header)
    return missing


def _find_header(table: list[list], spec: FormSpec) -> tuple[int, dict[str, int], list[str]] | None:
    best = None
    for i, row in enumerate(table[:HEADER_SCAN_ROWS]):
        mapping, ignored = map_headers(row, spec)
        required_hits = sum(1 for c in spec.columns if c.required and c.key in mapping)
        score = (required_hits, len(mapping))
        if mapping and (best is None or score > best[0]):
            best = (score, i, mapping, ignored)
    return None if best is None else best[1:]


def _is_blank(row: list) -> bool:
    return all(v is None or (isinstance(v, str) and not v.strip()) for v in row)


@dataclass
class Located:
    """Where a form's header sits in an uploaded file, and how its columns were matched by alias."""

    sheet: str | None
    table: list[list]
    header_idx: int  # 0-based row of the header in ``table``
    mapping: dict[str, int]
    ignored: list[str]

    @property
    def headers(self) -> list:
        return list(self.table[self.header_idx])


def locate(content: bytes, file_name: str, spec: FormSpec) -> Located:
    """Pick the sheet and header row that best match the form (most required columns, then most columns)."""
    candidates = []
    for sheet, table in read_tables(content, file_name):
        found = _find_header(table, spec)
        if found is not None:
            candidates.append((len(_required(spec, found[1])), -len(found[1]), sheet, table, found))
    if not candidates:
        raise UploadError(f"양식 ({spec.code}) {spec.title}의 머리글 행을 찾지 못했습니다")
    candidates.sort(key=lambda c: (c[0], c[1]))
    _, _, sheet, table, (header_idx, mapping, ignored) = candidates[0]
    return Located(sheet, table, header_idx, mapping, ignored)


def missing_required(spec: FormSpec, mapping: dict[str, int]) -> list[str]:
    """Headers of required columns the mapping does not cover."""
    return _required(spec, mapping)


def data_rows(table: list[list], header_idx: int) -> list[tuple[int, list]]:
    """(spreadsheet row number, cells) below the header, without blank rows and the form's '예시' row."""
    rows = [(header_idx + 2 + n, row) for n, row in enumerate(table[header_idx + 1:])]
    rows = [(n, r) for n, r in rows if not _is_blank(r)]
    return [(n, r) for n, r in rows if not any(str(v).strip().lower() in EXAMPLE_MARKERS for v in r[:2] if v is not None)]


def _cell(row: list, idx: int | None):
    return row[idx] if idx is not None and 0 <= idx < len(row) else None


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _records(rows: list[tuple[int, list]], mapping: dict[str, int], spec: FormSpec) -> list[tuple[int, str, dict]]:
    """Raw cells per output row: (row number, part, {column key: raw}).

    A wide file (a ``wide_of`` column is mapped) gives one row per semester: the From row reads the normal
    columns, the To row reads the ``wide_of`` copies where mapped and shares the rest. A semester whose own
    columns are all empty gives no row (TC-19).
    """
    base = [c for c in spec.columns if c.wide_of is None]
    twins = {c.wide_of: c.key for c in spec.columns if c.wide_of is not None and c.key in mapping}
    out = []
    for row_no, row in rows:
        first = {c.key: _cell(row, mapping.get(c.key)) for c in base}
        if not twins:
            out.append((row_no, "", first))
            continue
        second = {k: (_cell(row, mapping[twins[k]]) if k in twins else v) for k, v in first.items()}
        for part, rec in (("From", first), ("To", second)):
            if not all(_blank(rec[k]) for k in twins):
                out.append((row_no, part, rec))
    return out


def parse_table(table: list[list], header_idx: int, mapping: dict[str, int], spec: FormSpec,
                row_limit: int, sheet: str | None = None, ignored: list[str] | None = None) -> ParsedFile:
    """Parse the rows under ``header_idx`` with the given column mapping ({column key: column index})."""
    mapping = dict(mapping)
    legacy_paid = False
    for key, fallback in FALLBACK_COLUMNS.items():
        if key[0] == spec.code and key[1] not in mapping and fallback in mapping:
            mapping[key[1]] = mapping.pop(fallback)
            legacy_paid = True

    rows = data_rows(table, header_idx)
    if len(rows) > row_limit:
        raise UploadError(f"행이 {len(rows):,}개로 한도({row_limit:,}행)를 넘습니다")

    parsed: list[ParsedRow] = []
    seen: dict[tuple, str] = {}
    columns = [c for c in spec.columns if c.wide_of is None]
    for row_no, part, raw_values in _records(rows, mapping, spec):
        item = ParsedRow(row_no=row_no, values={}, part=part)
        for column in columns:
            raw = raw_values.get(column.key)
            try:
                value = column.parse(raw)
            except ValueError as exc:
                item.errors.append(f"{column.header}: {exc}")
                value = None
            if value is None and column.required and not any(e.startswith(column.header) for e in item.errors):
                item.errors.append(f"{column.header} 누락")
            item.values[column.key] = value
        if legacy_paid:
            item.values["legacy_paid_header"] = True
        if spec.check:
            # A column that failed to parse reads as empty: don't report it a second time as missing.
            failed = [c.header for c in columns if any(e.startswith(f"{c.header}:") for e in item.errors)]
            item.errors.extend(e for e in spec.check(item.values) if not any(h in e for h in failed))
        if spec.warn:
            item.warnings.extend(spec.warn(item.values))
        if spec.unique and all(item.values.get(k) is not None for k in spec.unique):
            key = tuple(item.values[k] for k in spec.unique)
            if key in seen:
                item.errors.append(f"중복 행: {seen[key]}과 같은 {'·'.join(spec.column(k).header for k in spec.unique)}")
            else:
                seen[key] = item.label
        parsed.append(item)
    return ParsedFile(sheet, header_idx + 1, mapping, list(ignored or []), parsed)


def parse_upload(content: bytes, file_name: str, spec: FormSpec, row_limit: int) -> ParsedFile:
    found = locate(content, file_name, spec)
    missing = missing_required(spec, found.mapping)
    if missing:
        raise UploadError(f"필수 열이 없습니다: {', '.join(missing)}")
    return parse_table(found.table, found.header_idx, found.mapping, spec, row_limit, found.sheet, found.ignored)
