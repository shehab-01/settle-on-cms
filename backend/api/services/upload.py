"""Excel upload pipeline: parse -> analyze (validate + preview) -> commit.

analyze() writes nothing. commit_records() upserts by student_no, writes an
upload_batches row + audit, and triggers the relevant indicator recalc.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.services.recalc import (
    recalc_dropout,
    recalc_illegal_stay,
    recalc_language,
    recalc_law_education,
    recalc_tuition,
)
from api.services.upload_schemas import COERCERS, TemplateSpec, normalize_header
from models.domain import (
    DropoutRecord,
    IllegalStayConfirmation,
    LawEducationCompletion,
    Student,
    TopikScore,
    TuitionRecord,
)
from models.foundation import AuditLog
from models.operations import UploadBatch

CURRENT_EVAL_YEAR = 2026
MAX_ROWS = 20000
MAX_ERRORS_RETURNED = 100

_TARGET_MODEL = {
    "students": Student,
    "illegal_stay_confirmations": IllegalStayConfirmation,
    "dropout_records": DropoutRecord,
    "law_education_completions": LawEducationCompletion,
    "tuition_records": TuitionRecord,
    "topik_scores": TopikScore,
}

_RECALC_FN = {
    "illegal_stay": recalc_illegal_stay,
    "dropout": recalc_dropout,
    "law_education": recalc_law_education,
    "tuition": recalc_tuition,
    "language": recalc_language,
}


@dataclass
class RowError:
    row: int
    field: str
    message: str


@dataclass
class Analysis:
    total: int
    valid_records: list[dict]
    errors: list[RowError]
    insert: int
    update: int

    @property
    def valid(self) -> int:
        return len(self.valid_records)

    @property
    def error(self) -> int:
        return self.total - self.valid


def _parse_workbook(data: bytes) -> tuple[list, list[tuple]]:
    try:
        wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"could not read workbook: {exc}") from exc
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not rows:
        raise ValueError("workbook is empty")
    headers = list(rows[0])
    data_rows = [
        r for r in rows[1:]
        if any(c is not None and str(c).strip() != "" for c in r)
    ]
    return headers, data_rows


def _map_columns(spec: TemplateSpec, headers: list) -> tuple[dict[str, int], list[str]]:
    norm_headers = {normalize_header(h): i for i, h in enumerate(headers)}
    field_to_idx: dict[str, int] = {}
    for col in spec.columns:
        for alias in col.norm_aliases():
            if alias in norm_headers:
                field_to_idx[col.field] = norm_headers[alias]
                break
    missing = [c.field for c in spec.columns if c.required and c.field not in field_to_idx]
    return field_to_idx, missing


async def _existing_student_nos(session: AsyncSession, tenant_id, keys: set[str]) -> set[str]:
    if not keys:
        return set()
    rows = await session.execute(
        select(Student.student_no).where(
            Student.tenant_id == tenant_id, Student.student_no.in_(keys)
        )
    )
    return {r[0] for r in rows}


async def _existing_target_keys(
    session: AsyncSession, spec: TemplateSpec, tenant_id, keys: set[str]
) -> set[str]:
    model = _TARGET_MODEL[spec.target]
    if not keys:
        return set()
    rows = await session.execute(
        select(model.student_no).where(
            model.tenant_id == tenant_id, model.student_no.in_(keys)
        )
    )
    return {r[0] for r in rows}


async def analyze(
    spec: TemplateSpec, data: bytes, session: AsyncSession, tenant_id
) -> Analysis:
    headers, data_rows = _parse_workbook(data)
    if len(data_rows) > MAX_ROWS:
        raise ValueError(f"too many rows ({len(data_rows)} > {MAX_ROWS})")

    field_to_idx, missing = _map_columns(spec, headers)
    if missing:
        return Analysis(
            total=len(data_rows),
            valid_records=[],
            errors=[RowError(0, m, f"required column '{m}' is missing") for m in missing],
            insert=0,
            update=0,
        )

    coercers = {c.field: COERCERS[c.kind] for c in spec.columns}

    candidates: list[tuple[int, dict]] = []
    errors: list[RowError] = []

    for offset, raw_row in enumerate(data_rows):
        sheet_row = offset + 2
        record: dict = {}
        row_errors: list[RowError] = []
        for col in spec.columns:
            idx = field_to_idx.get(col.field)
            raw = raw_row[idx] if idx is not None and idx < len(raw_row) else None
            if raw is None or str(raw).strip() == "":
                if col.required:
                    row_errors.append(RowError(sheet_row, col.field, "required value is empty"))
                continue
            value, err = coercers[col.field](raw)
            if err:
                row_errors.append(RowError(sheet_row, col.field, err))
            elif value is not None:
                record[col.field] = value
        if not record.get(spec.key) and not any(e.field == spec.key for e in row_errors):
            row_errors.append(RowError(sheet_row, spec.key, "required value is empty"))
        if row_errors:
            errors.extend(row_errors)
        else:
            candidates.append((sheet_row, record))

    keys = {rec[spec.key] for _, rec in candidates}

    if spec.match == "error_if_missing":
        existing_students = await _existing_student_nos(session, tenant_id, keys)
        kept: list[tuple[int, dict]] = []
        for sheet_row, rec in candidates:
            if rec[spec.key] not in existing_students:
                errors.append(
                    RowError(sheet_row, spec.key, f"student {rec[spec.key]} not found — upload student info first")
                )
            else:
                kept.append((sheet_row, rec))
        candidates = kept
        keys = {rec[spec.key] for _, rec in candidates}

    existing_target = await _existing_target_keys(session, spec, tenant_id, keys)
    insert = sum(1 for _, rec in candidates if rec[spec.key] not in existing_target)
    update = len(candidates) - insert

    errors.sort(key=lambda e: (e.row, e.field))
    return Analysis(
        total=len(data_rows),
        valid_records=[rec for _, rec in candidates],
        errors=errors[:MAX_ERRORS_RETURNED],
        insert=insert,
        update=update,
    )


async def commit_records(
    spec: TemplateSpec,
    analysis: Analysis,
    session: AsyncSession,
    tenant_id,
    uploader: str,
) -> dict:
    model = _TARGET_MODEL[spec.target]
    non_key_fields = [c.field for c in spec.columns if c.field != spec.key]

    for rec in analysis.valid_records:
        values = {"tenant_id": tenant_id, **rec}
        set_fields = [f for f in non_key_fields if f in rec]
        stmt = pg_insert(model).values(**values)
        if set_fields:
            stmt = stmt.on_conflict_do_update(
                index_elements=["tenant_id", "student_no"],
                set_={f: getattr(stmt.excluded, f) for f in set_fields},
            )
        else:
            stmt = stmt.on_conflict_do_nothing(index_elements=["tenant_id", "student_no"])
        await session.execute(stmt)

    now = datetime.utcnow()
    batch = UploadBatch(
        tenant_id=tenant_id,
        template_code=spec.code,
        uploader=uploader,
        total_count=analysis.total,
        success_count=analysis.valid,
        error_count=analysis.error,
        uploaded_at=now,
    )
    session.add(batch)
    await session.flush()

    session.add(
        AuditLog(
            tenant_id=tenant_id,
            action="UPLOAD_COMMIT",
            target_type="upload_batches",
            target_id=str(batch.id),
            meta={
                "template": spec.code,
                "total": analysis.total,
                "success": analysis.valid,
                "error": analysis.error,
                "insert": analysis.insert,
                "update": analysis.update,
            },
        )
    )

    recalc = None
    recalc_fn = _RECALC_FN.get(spec.recalc) if spec.recalc else None
    if recalc_fn is not None:
        result = await recalc_fn(session, tenant_id=tenant_id, eval_year=CURRENT_EVAL_YEAR)
        if isinstance(result, list):  # multi sub-rate indicator (language)
            recalc = {
                "indicator": result[0].indicator_code,
                "eval_year": CURRENT_EVAL_YEAR,
                "sub_results": [
                    {
                        "applicant_type": r.applicant_type,
                        "numerator": int(r.numerator),
                        "denominator": int(r.denominator),
                        "calculated_value": str(r.calculated_value),
                        "passed": r.passed,
                    }
                    for r in result
                ],
                "passed": all(r.passed for r in result),
            }
        else:
            recalc = {
                "indicator": result.indicator_code,
                "eval_year": CURRENT_EVAL_YEAR,
                "numerator": int(result.numerator),
                "denominator": int(result.denominator),
                "calculated_value": str(result.calculated_value),
                "passed": result.passed,
                "risk_status": result.risk_status,
            }

    return {
        "batch_id": str(batch.id),
        "type": spec.display,
        "uploader": uploader,
        "datetime": now.strftime("%Y.%m.%d %H:%M"),
        "total": f"{analysis.total}명",
        "success": f"{analysis.valid}명",
        "error": f"{analysis.error}명",
        "recalc": recalc,
    }
