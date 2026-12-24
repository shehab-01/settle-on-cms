"""보완 입력 (WO-18, X-03): list the 미입력 items that hold an indicator at 확정 불가, and fill them in.

Values typed on the screen go through the same column parsers as the official form uploads
(``ieqas_upload.SPECS``), so "Y", "2025-09-01", "학부" or "2026년도 1학기" mean what they mean in a file.
Each change is audited and kept in ``supplement_inputs``; the caller recalculates.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.services import ieqas_vocab as vocab
from api.services.ieqas_recalc import context_for, load_data, load_ruleset
from api.services.ieqas_undo import hidden_inputs
from api.services.ieqas_upload import SPECS
from ieqas.calc.missing import FIELD_LABELS, FORM_LAW_PROGRAMS, FORM_STUDENTS, FORM_TUITION
from ieqas.calc.tuition import PAYMENT_FULL, PAYMENT_PARTIAL, PAYMENT_SPLIT
from ieqas.pipeline import calculate, missing_list, optional_list
from models import AuditLog, LawEducationSession, Student, SupplementInput, Tenant, TuitionRecord

# source form → field (form column key) → (DB column, convert the parsed core value to the stored value)
_same = lambda v: v  # noqa: E731
FIELDS = {
    FORM_STUDENTS: {
        "program_level": ("degree_program", lambda v: vocab.from_core(vocab.DEGREE_PROGRAM, v)),
        "admission_kind": ("admission_kind", lambda v: vocab.from_core(vocab.ADMISSION_KIND, v)),
        "entry_track": ("entry_track", lambda v: vocab.from_core(vocab.ENTRY_TRACK, v)),
        "admission_term": ("admission_term", _same),
        "enrollment_status": ("academic_status", lambda v: vocab.from_core(vocab.ACADEMIC_STATUS, v)),
        "status_changed_on": ("status_changed_on", _same),
    },
    FORM_TUITION: {
        "billed_amount": ("billed_amount", _same),
        "refunded": ("refunded", _same),
        "payment_method": ("payment_method",
                           lambda v: v if v in (PAYMENT_FULL, PAYMENT_SPLIT, PAYMENT_PARTIAL) else None),
        "returned_on": ("returned_on", _same),
        "scholarship_type": ("scholarship_type", _same),
        "scholarship_confirmed": ("scholarship_confirmed", _same),
        "scholarship_settled": ("scholarship_settled", _same),
    },
    FORM_LAW_PROGRAMS: {
        "edu_date": ("education_date", _same),
        "minutes": ("minutes", _same),
    },
}


class SupplementError(ValueError):
    """Items that cannot be applied, each with its message (nothing is applied then)."""

    def __init__(self, problems: list[dict]):
        super().__init__("; ".join(p["message"] for p in problems))
        self.problems = problems


async def missing(session: AsyncSession, tenant: Tenant) -> dict:
    rules = await load_ruleset(session, tenant)
    ctx = context_for(tenant, rules)
    data = await load_data(session, tenant, rules)
    calc = calculate(data, ctx)
    items = missing_list(data, calc, ctx)
    counts: dict[str, int] = {}
    for item in items:
        for key in item["indicators"]:
            counts[key] = counts.get(key, 0) + 1
    return {"count": len(items), "by_indicator": counts, "items": items,
            "optional": optional_list(data, calc),  # hold nothing back: read as 완납 / 학적변동일 until corrected
            "hidden": [{**h, "label": FIELD_LABELS.get(h["field"], h["field"])} for h in await hidden_inputs(session, tenant)],
            "fields": {src: {f: FIELD_LABELS.get(f, f) for f in fields} for src, fields in FIELDS.items()}}


@dataclass
class _Change:
    row: object
    column: str
    before: object
    after: object
    item: dict


async def _target(session: AsyncSession, tenant: Tenant, item: dict):
    source = item.get("source")
    if source == FORM_STUDENTS:
        return await session.scalar(select(Student).where(
            Student.tenant_id == tenant.id, Student.course_type == tenant.course_type,
            Student.student_no == item.get("student_no")))
    if source == FORM_TUITION:  # one row per 학번 and 학기 (uq_tuition_tenant_student_semester)
        return await session.scalar(select(TuitionRecord).where(
            TuitionRecord.tenant_id == tenant.id, TuitionRecord.student_no == item.get("student_no"),
            TuitionRecord.semester == item.get("semester")))
    if source == FORM_LAW_PROGRAMS:
        return await session.scalar(select(LawEducationSession).where(
            LawEducationSession.tenant_id == tenant.id, LawEducationSession.session_no == item.get("program_id")))
    return None


def _where(item: dict) -> str:
    parts = [item.get(k) for k in ("student_no", "semester", "program_id") if item.get(k)]
    return " ".join(str(p) for p in parts)


async def apply(session: AsyncSession, tenant: Tenant, items: list[dict], user=None) -> int:
    """Fill in ``items`` ({source, field, value, student_no | semester | program_id}); all or nothing."""
    problems, changes = [], []
    for i, item in enumerate(items):
        source, key = str(item.get("source") or ""), str(item.get("field") or "")
        if source not in FIELDS or key not in FIELDS[source]:
            hint = " (내국인 집계는 대학 기준 설정에서 입력합니다)" if source == "10" else ""
            problems.append({"index": i, "message": f"보완 입력할 수 없는 항목입니다: 양식 {source} {key}{hint}"})
            continue
        label = FIELD_LABELS.get(key) or SPECS[source].column(key).header
        raw = item.get("value")
        try:
            parsed = SPECS[source].column(key).parse(raw)
        except ValueError as exc:
            problems.append({"index": i, "message": f"{_where(item)} {label}: {exc}"})
            continue
        if parsed is None:
            problems.append({"index": i, "message": f"{_where(item)} {label}: 값을 입력하세요"})
            continue
        row = await _target(session, tenant, item)
        if row is None:
            problems.append({"index": i, "message": f"대상을 찾을 수 없습니다: 양식 {source} {_where(item)}"})
            continue
        column, convert = FIELDS[source][key]
        try:
            value = convert(parsed)
        except ValueError:
            value = None
        if value is None:
            problems.append({"index": i, "message": f"{_where(item)} {label}: 알 수 없는 값입니다 ({raw})"})
            continue
        changes.append(_Change(row, column, getattr(row, column), value, item))
    if problems:
        raise SupplementError(problems)
    typed = {_key(t): t for t in await session.scalars(select(SupplementInput).where(
        SupplementInput.tenant_id == tenant.id))}
    for c in changes:
        setattr(c.row, c.column, c.after)
        key = _key(SupplementInput(
            source=c.item["source"], field=c.item["field"], student_no=getattr(c.row, "student_no", None),
            semester=getattr(c.row, "semester", None), program_id=getattr(c.row, "session_no", None)))
        if key not in typed:
            typed[key] = SupplementInput(tenant_id=tenant.id, **dict(zip(KEY, key, strict=True)))
            session.add(typed[key])
        typed[key].value, typed[key].updated_by, typed[key].hidden = _plain(c.after), getattr(user, "id", None), False
        session.add(AuditLog(
            tenant_id=tenant.id, actor_user_id=getattr(user, "id", None), action="IEQAS_SUPPLEMENT",
            target_type=c.row.__tablename__, target_id=str(c.row.id),
            meta={"summary": f"보완 입력: 양식 {c.item['source']} {_where(c.item)} {c.item['field']}",
                  "before": {c.column: _plain(c.before)}, "after": {c.column: _plain(c.after)}},
        ))
    await session.flush()
    return len(changes)


KEY = ("source", "field", "student_no", "semester", "program_id")


def _key(t: SupplementInput) -> tuple:
    return tuple(getattr(t, k) for k in KEY)


def _plain(value):
    return value.isoformat() if hasattr(value, "isoformat") else value
