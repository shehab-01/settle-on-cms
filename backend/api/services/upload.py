"""Excel upload pipeline: parse -> analyze (validate + preview) -> commit.

analyze() writes nothing. commit_records() upserts by student_no, writes an
upload_batches row + audit, and triggers the relevant indicator recalc.

Column mapping (docs/upload-mapping.md): headers are matched to template fields
via the alias table in upload_schemas.py; an explicit {field: column-index}
mapping can override that, and per-tenant mappings are saved in
upload_mapping_profiles keyed by the header fingerprint and auto-applied.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy import func, select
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
    AttendanceRecord,
    DropoutRecord,
    IllegalStayConfirmation,
    LawEducationCompletion,
    LawEducationSession,
    Student,
    TopikScore,
    TuitionRecord,
    VisaRecord,
)
from api.config import tenant_eval_year
from api.services.ieqas_recalc import recalculate_quietly
from models.foundation import AuditLog
from models.operations import UploadBatch, UploadMappingProfile

MAX_ROWS = 20000
MAX_ERRORS_RETURNED = 100

_TARGET_MODEL = {
    "students": Student,
    "illegal_stay_confirmations": IllegalStayConfirmation,
    "dropout_records": DropoutRecord,
    "law_education_completions": LawEducationCompletion,
    "law_education_sessions": LawEducationSession,
    "tuition_records": TuitionRecord,
    "topik_scores": TopikScore,
    "visa_records": VisaRecord,
    "attendance_records": AttendanceRecord,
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
    # column-mapping context (docs/upload-mapping.md)
    mapping_info: dict = field(default_factory=dict)   # columns/fields payload for the UI
    fingerprint: str | None = None                     # header fingerprint
    effective_mapping: dict[str, int] = field(default_factory=dict)  # field -> col idx
    profile_applied: bool = False                      # a saved profile was auto-applied

    @property
    def valid(self) -> int:
        return len(self.valid_records)

    @property
    def error(self) -> int:
        return self.total - self.valid


HEADER_SCAN_ROWS = 20  # how deep to look for the header row (banner sheets)


def _detect_header_row(spec: TemplateSpec, rows: list[tuple]) -> int:
    """Index of the row that best matches the template's known aliases.

    Official IEQAS sheets carry banner/summary rows above the real header; the
    row with the most alias hits is the header. Zero hits everywhere -> row 0
    (old behavior; the mapping UI takes over from there).
    """
    alias_sets = [c.norm_aliases() for c in spec.columns]
    best_idx, best_score = 0, 0
    for i, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        norm = {normalize_header(c) for c in row if c is not None and str(c).strip()}
        score = sum(1 for aliases in alias_sets if aliases & norm)
        if score > best_score:
            best_idx, best_score = i, score
    return best_idx


def _parse_workbook(data: bytes, spec: TemplateSpec) -> tuple[list, list[tuple], int]:
    try:
        wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"could not read workbook: {exc}") from exc
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not rows:
        raise ValueError("workbook is empty")
    header_idx = _detect_header_row(spec, rows)
    headers = list(rows[header_idx])
    data_rows = [
        r for r in rows[header_idx + 1:]
        if any(c is not None and str(c).strip() != "" for c in r)
    ]
    return headers, data_rows, header_idx


def header_fingerprint(headers: list) -> str:
    """Order-sensitive hash of the normalized header row. The same layout
    (same columns, same order) always fingerprints identically, so a saved
    mapping profile can be re-applied; a reordered file must be re-mapped."""
    joined = "\x1f".join(normalize_header(h) for h in headers)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def _map_columns(
    spec: TemplateSpec, headers: list, override: dict[str, int | None] | None = None
) -> tuple[dict[str, int], list[str]]:
    norm_headers = {normalize_header(h): i for i, h in enumerate(headers)}
    field_to_idx: dict[str, int] = {}
    for col in spec.columns:
        for alias in col.norm_aliases():
            if alias in norm_headers:
                field_to_idx[col.field] = norm_headers[alias]
                break
    if override:
        known = {c.field for c in spec.columns}
        for fname, idx in override.items():
            if fname not in known:
                raise ValueError(f"unknown field '{fname}' in mapping")
            if idx is None:
                field_to_idx.pop(fname, None)  # explicit "do not map"
                continue
            if not isinstance(idx, int) or not (0 <= idx < len(headers)):
                raise ValueError(f"mapping column index out of range for '{fname}': {idx}")
            field_to_idx[fname] = idx
    missing = [c.field for c in spec.columns if c.required and c.field not in field_to_idx]
    return field_to_idx, missing


def _field_label(col) -> str:
    """Korean display label — the first alias is the canonical Korean name."""
    return col.aliases[0] if col.aliases else col.field


def _mapping_info(
    spec: TemplateSpec,
    headers: list,
    data_rows: list[tuple],
    field_to_idx: dict[str, int],
    *,
    header_row: int,
    fingerprint: str,
    profile_applied: bool,
) -> dict:
    """The payload the mapping UI needs: every file column (with sample values)
    and every template field (with its current match)."""
    columns = []
    for i, h in enumerate(headers):
        samples: list[str] = []
        for r in data_rows[:8]:
            if i < len(r) and r[i] is not None and str(r[i]).strip():
                samples.append(str(r[i])[:40])
            if len(samples) == 3:
                break
        header_text = str(h).replace("\n", " ").strip() if h is not None else ""
        columns.append({"index": i, "header": header_text or f"열 {i + 1}", "samples": samples})
    fields = [
        {
            "field": c.field,
            "label": _field_label(c),
            "required": c.required,
            "kind": c.kind,
            "matched": field_to_idx.get(c.field),
        }
        for c in spec.columns
    ]
    return {
        "header_row": header_row + 1,  # 1-based, as shown in Excel
        "fingerprint": fingerprint,
        "profile_applied": profile_applied,
        "columns": columns,
        "fields": fields,
    }


async def find_mapping_profile(
    session: AsyncSession, tenant_id, spec: TemplateSpec, fingerprint: str
) -> UploadMappingProfile | None:
    return await session.scalar(
        select(UploadMappingProfile).where(
            UploadMappingProfile.tenant_id == tenant_id,
            UploadMappingProfile.template_code == spec.code,
            UploadMappingProfile.header_fingerprint == fingerprint,
        )
    )


async def save_mapping_profile(
    session: AsyncSession,
    *,
    tenant_id,
    spec: TemplateSpec,
    fingerprint: str,
    mapping: dict[str, int],
    name: str | None = None,
) -> None:
    """Upsert the effective mapping for this tenant + template + header shape."""
    stmt = pg_insert(UploadMappingProfile).values(
        tenant_id=tenant_id,
        template_code=spec.code,
        header_fingerprint=fingerprint,
        mapping=mapping,
        name=name,
    ).on_conflict_do_update(
        constraint="uq_upload_mapping_profile",
        set_={"mapping": mapping, "name": name, "updated_at": func.now()},
    )
    await session.execute(stmt)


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
    key_col = getattr(model, spec.key)  # natural key (student_no or session_no)
    rows = await session.execute(
        select(key_col).where(model.tenant_id == tenant_id, key_col.in_(keys))
    )
    return {r[0] for r in rows}


async def analyze(
    spec: TemplateSpec,
    data: bytes,
    session: AsyncSession,
    tenant_id,
    mapping: dict[str, int | None] | None = None,
    use_profile: bool = True,
) -> Analysis:
    """Validate a workbook. `mapping` ({field: column index, None = unmap})
    overrides alias matching; without it, a saved profile matching the header
    fingerprint is auto-applied (use_profile=False to disable)."""
    headers, data_rows, header_row = _parse_workbook(data, spec)
    if len(data_rows) > MAX_ROWS:
        raise ValueError(f"too many rows ({len(data_rows)} > {MAX_ROWS})")

    fingerprint = header_fingerprint(headers)
    profile_applied = False
    if mapping is None and use_profile:
        profile = await find_mapping_profile(session, tenant_id, spec, fingerprint)
        if profile is not None:
            mapping = {k: int(v) for k, v in profile.mapping.items()}
            profile_applied = True

    field_to_idx, missing = _map_columns(spec, headers, mapping)

    def _info() -> dict:
        return _mapping_info(
            spec, headers, data_rows, field_to_idx,
            header_row=header_row, fingerprint=fingerprint,
            profile_applied=profile_applied,
        )

    if missing:
        return Analysis(
            total=len(data_rows),
            valid_records=[],
            errors=[RowError(0, m, f"required column '{m}' is missing") for m in missing],
            insert=0,
            update=0,
            mapping_info=_info(),
            fingerprint=fingerprint,
            effective_mapping=dict(field_to_idx),
            profile_applied=profile_applied,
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
        mapping_info=_info(),
        fingerprint=fingerprint,
        effective_mapping=dict(field_to_idx),
        profile_applied=profile_applied,
    )


async def commit_records(
    spec: TemplateSpec,
    analysis: Analysis,
    session: AsyncSession,
    tenant_id,
    uploader: str,
    actor_user_id=None,
) -> dict:
    model = _TARGET_MODEL[spec.target]
    non_key_fields = [c.field for c in spec.columns if c.field != spec.key]

    for rec in analysis.valid_records:
        values = {"tenant_id": tenant_id, **rec}
        set_fields = [f for f in non_key_fields if f in rec]
        conflict_key = ["tenant_id", spec.key]  # (tenant_id, student_no|session_no)
        stmt = pg_insert(model).values(**values)
        if set_fields:
            stmt = stmt.on_conflict_do_update(
                index_elements=conflict_key,
                set_={f: getattr(stmt.excluded, f) for f in set_fields},
            )
        else:
            stmt = stmt.on_conflict_do_nothing(index_elements=conflict_key)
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
            actor_user_id=actor_user_id,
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
        eval_year = await tenant_eval_year(session, tenant_id)
        try:
            result = await recalc_fn(
                session, tenant_id=tenant_id, eval_year=eval_year, actor_user_id=actor_user_id
            )
        except ValueError as exc:
            # Missing prerequisite (e.g. tuition needs the domestic-tuition baseline).
            # The uploaded rows still commit; recalc runs later (Settings save or
            # POST /admin/recalc-all) once the baseline is set.
            result = None
            recalc = {"ok": False, "error": str(exc)}
        if isinstance(result, list):  # multi sub-rate indicator (language)
            recalc = {
                "indicator": result[0].indicator_code,
                "eval_year": eval_year,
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
        elif result is not None:
            recalc = {
                "indicator": result.indicator_code,
                "eval_year": eval_year,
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
        "ieqas": await recalculate_quietly(session, tenant_id),  # every form feeds v2.3
    }
