"""직전 업로드 되돌리기 (WO-U5; the CEO's answer 6 of 2026-12-24).

Every confirm keeps what it replaced (``upload_undos``), for the last upload of a school's 평가연도 only: forms depend
on each other, so going back further would leave them out of step. An undo

- puts the form's own data back as it was before the file, including the students form (1) dropped and their records;
- keeps the 소명 and 보완 입력 typed since the upload, by 학번. They are found by comparing the rows now with the rows
  as the file left them, so an earlier value the file had replaced comes back with the data;
- hides, never deletes, what was typed for a row or student that is gone ("대상 아님"): it is not calculated and not in
  the lists. When an upload brings the student or row back, it is used again, unless the file has its own value.

``preview`` says what an undo would do; ``undo`` does it and recalculates.
"""

from __future__ import annotations

import gzip
import json
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import delete, insert, select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from api.services.ieqas_recalc import recalculate_quietly
from api.services.tenant_reset import _plain as plain
from api.timefmt import kst_text, now_utc
from database import Base
from ieqas.domain import CLAIM_CODES, CLAIM_HIDDEN, ROW_CLAIM_REASONS, Indicator
from models import (
    AuditLog,
    ExemptionRecord,
    LawEducationCompletion,
    LawEducationSession,
    Student,
    SupplementInput,
    Tenant,
    TuitionRecord,
    UploadBatch,
    UploadUndo,
)

# form → its table, and the columns that name one row (None: nothing on a screen edits these rows)
FORM_TABLES = {
    "1": ("students", ("student_no",)),
    "2": ("language_scores", None),
    "3": ("visa_records", ("student_no",)),
    "4": ("attendance_records", None),
    "5": ("illegal_stay_confirmations", None),
    "6": ("tuition_records", ("student_no", "semester")),
    "7": ("law_education_completions", ("student_no", "session_no")),
    "9": ("law_education_sessions", ("session_no",)),
}
CLAIM_FORMS = {"2": (str(Indicator.LANG_NEW), str(Indicator.LANG_ENROLLED)), "8": (str(Indicator.DROPOUT),)}
TYPED_MODELS = {"1": (Student, ("student_no",)), "6": (TuitionRecord, ("student_no", "semester")),
                "7": (LawEducationCompletion, ("student_no", "session_no")),
                "9": (LawEducationSession, ("session_no",))}
CLAIM_FIELD = "claim"  # SupplementInput.field of a form row's 소명 kept after the row went away
ROW_CLAIM = ("is_claim", "claim_reason", "claim_memo")
ROW_CLAIM_INDICATOR = {"6": str(Indicator.TUITION), "7": str(Indicator.LAW_EDU)}
CLAIM_CONTENT = ("code", "other_reason", "evidence_ref", "status", "term", "pretest_score", "completed_on")
NOT_CONTENT = {"id", "tenant_id", "eval_year", "row_no", "created_at", "updated_at"}
LISTED = 50  # 학번 named in the confirm window


class UndoError(ValueError):
    """There is no upload to undo, or it is not the one the user confirmed."""


def _table(name: str):
    return Base.metadata.tables[name]


def _scope(table, tenant: Tenant) -> list:
    out = [table.c.tenant_id == tenant.id]
    if "eval_year" in table.c:
        out.append(table.c.eval_year == tenant.eval_year)
    if "course_type" in table.c:
        out.append(table.c.course_type == tenant.course_type)
    return out


async def _rows(session: AsyncSession, table, where: list) -> list[dict]:
    order = [table.c[c] for c in ("row_no", "student_no", "id") if c in table.c]
    return [{k: plain(v) for k, v in row.items()}
            for row in (await session.execute(select(table).where(*where).order_by(*order))).mappings()]


def _typed(table, row: dict) -> dict:
    """A kept row back as values of its columns (a column added since keeps its default)."""
    out = {}
    for name, value in row.items():
        if name not in table.c:
            continue
        kind = table.c[name].type.python_type if value is not None else None
        if kind is uuid.UUID:
            value = uuid.UUID(value)
        elif kind is datetime:
            value = datetime.fromisoformat(value)
        elif kind is date:
            value = date.fromisoformat(value)
        elif kind is Decimal:
            value = Decimal(value)
        out[name] = value
    return out


def typed_value(table, column: str, value):
    """One JSON value back as the column's type."""
    return _typed(table, {column: value})[column]


async def _insert(session: AsyncSession, table, rows: list[dict]) -> None:
    if rows:  # one statement with many parameter sets: a VALUES list of thousands of rows takes seconds to build
        await session.execute(insert(table), [_typed(table, r) for r in rows])


# ───────────── keeping (called by the confirm) ─────────────


async def capture(session: AsyncSession, tenant: Tenant, form: str, *, nos: list[str] | None = None) -> dict:
    """The rows form ``form`` owns, by table. ``nos``: only these 학번 (the visa file merges)."""
    out = {}
    if form in FORM_TABLES:
        table = _table(FORM_TABLES[form][0])
        out[table.name] = await _rows(session, table, _scope(table, tenant) + (
            [table.c.student_no.in_(nos)] if nos is not None else []))
    if form in CLAIM_FORMS:
        t = ExemptionRecord.__table__
        out[t.name] = await _rows(session, t, [*_scope(t, tenant), t.c.indicator.in_(CLAIM_FORMS[form]),
                                               t.c.status != CLAIM_HIDDEN])
    return out


async def linked(session: AsyncSession, tenant: Tenant, nos: list[str]) -> dict[str, list[dict]]:
    """The records that go with these students (every table whose foreign key cascades from the roster)."""
    out = {}
    for table in Base.metadata.sorted_tables:
        if nos and any(fk.referred_table.name == "students" for fk in table.foreign_key_constraints):
            rows = []
            for i in range(0, len(nos), 5000):
                rows += await _rows(session, table, [table.c.tenant_id == tenant.id,
                                                     table.c.eval_year == tenant.eval_year,
                                                     table.c.student_no.in_(nos[i:i + 5000])])
            if rows:
                out[table.name] = rows
    return out


async def _claims_of(session: AsyncSession, tenant: Tenant, nos: list[str]) -> list[dict]:
    t = ExemptionRecord.__table__
    return await _rows(session, t, [*_scope(t, tenant), t.c.student_no.in_(nos), t.c.status != CLAIM_HIDDEN]) \
        if nos else []


async def keep(session: AsyncSession, tenant: Tenant, batch: UploadBatch, form: str, doc: dict) -> None:
    """Store what ``batch`` replaced, in place of the previous upload's."""
    await session.execute(delete(UploadUndo).where(UploadUndo.tenant_id == tenant.id))
    session.add(UploadUndo(tenant_id=tenant.id, batch_id=batch.id, form=form, content=gzip.compress(
        json.dumps(doc, ensure_ascii=False).encode("utf-8"))))
    await session.flush()


class Keeper:
    """Around one confirm: ``before()``, the form's changes, ``after()``, then ``store(batch)``."""

    def __init__(self, session: AsyncSession, tenant: Tenant, form: str, nos: list[str] | None = None):
        self.session, self.tenant, self.form, self.nos = session, tenant, form, nos
        self.doc: dict = {"nos": nos}

    async def before(self, in_file: set[str] | None = None) -> None:
        """``in_file``: the 학번 of a form (1) file; the others are dropped with their records."""
        self.doc["before"] = await capture(self.session, self.tenant, self.form, nos=self.nos)
        self.doc["typed"] = await _rows(self.session, SupplementInput.__table__, self._typed_here())
        if self.form == "1":
            old = {r["student_no"] for r in self.doc["before"]["students"]}
            self.doc["linked"] = await linked(self.session, self.tenant, sorted(old - in_file))
            self.doc["claims"] = await _claims_of(self.session, self.tenant, sorted(in_file - old))

    def _typed_here(self) -> list:
        t = SupplementInput.__table__
        return [*_scope(t, self.tenant), t.c.source == self.form, t.c.field != CLAIM_FIELD, t.c.hidden.is_(False)]

    async def after(self) -> int:
        """Also puts back what an earlier undo hid; returns how many. The file's rows replaced the ones 보완 입력 was typed
        on, so those records go (an undo brings them back with the rows)."""
        await self.session.execute(delete(SupplementInput).where(*self._typed_here()))
        doc = await capture(self.session, self.tenant, self.form, nos=self.nos)
        if self.form in FORM_TABLES and FORM_TABLES[self.form][1] is None:
            doc.pop(FORM_TABLES[self.form][0])  # never edited: the rows now are the file's
        self.doc["after"] = doc
        return await revive(self.session, self.tenant, self.form)

    async def store(self, batch: UploadBatch) -> None:
        await keep(self.session, self.tenant, batch, self.form, self.doc)


# ───────────── hidden entries ─────────────


def _key_of(t: SupplementInput) -> tuple:
    return {"1": (t.student_no,), "6": (t.student_no, t.semester), "7": (t.student_no, t.program_id),
            "9": (t.program_id,)}[t.source]


def _column(source: str, name: str) -> str:
    from api.services.ieqas_supplement import FIELDS  # it imports the upload service, which imports this module

    return FIELDS[source][name][0]


async def _hidden_inputs(session: AsyncSession, tenant: Tenant, source: str | None = None) -> list[SupplementInput]:
    return list(await session.scalars(select(SupplementInput).where(
        SupplementInput.tenant_id == tenant.id, SupplementInput.hidden.is_(True),
        *([SupplementInput.source == source] if source else [])).order_by(
        SupplementInput.source, SupplementInput.student_no, SupplementInput.semester, SupplementInput.program_id,
        SupplementInput.field)))


async def revive_claims(session: AsyncSession, tenant: Tenant) -> int:
    """소명 hidden by an undo count again when their student is back on the roster, unless there is a newer one."""
    records = list(await session.scalars(select(ExemptionRecord).where(
        ExemptionRecord.tenant_id == tenant.id, ExemptionRecord.status == CLAIM_HIDDEN)))
    if not records:
        return 0
    nos = {r.student_no for r in records}
    roster = set(await session.scalars(select(Student.student_no).where(
        Student.tenant_id == tenant.id, Student.student_no.in_(nos))))
    live = set((await session.execute(select(ExemptionRecord.indicator, ExemptionRecord.student_no).where(
        ExemptionRecord.tenant_id == tenant.id, ExemptionRecord.status != CLAIM_HIDDEN,
        ExemptionRecord.student_no.in_(nos)))).tuples())
    n = 0
    for r in records:
        if r.student_no in roster and (r.indicator, r.student_no) not in live:
            r.status, n = "claimed", n + 1
    await session.flush()
    return n


async def revive(session: AsyncSession, tenant: Tenant, form: str) -> int:
    """After a confirm: hidden entries whose row is back. The file's own value wins over a hidden one."""
    n = await revive_claims(session, tenant) if form == "1" else 0
    hidden = await _hidden_inputs(session, tenant, form) if form in TYPED_MODELS else []
    if not hidden:
        return n
    model, key = TYPED_MODELS[form]
    rows = {tuple(getattr(r, k) for k in key): r for r in await session.scalars(select(model).where(
        model.tenant_id == tenant.id, getattr(model, key[0]).in_({_key_of(t)[0] for t in hidden})))}
    for t in hidden:
        row = rows.get(_key_of(t))
        if row is None:
            continue
        if t.field == CLAIM_FIELD:
            if not row.is_claim:
                row.is_claim, row.claim_reason, row.claim_memo = True, t.value["reason"], t.value["memo"]
                n += 1
            await session.delete(t)  # the row holds it again, or the file brought another
            continue
        column = _column(form, t.field)
        if getattr(row, column) is None:
            setattr(row, column, typed_value(model.__table__, column, t.value))
            t.hidden, n = False, n + 1
            flag_modified(t, "updated_at")  # keeps the moment it was typed, which 보완 입력 shows
        else:
            await session.delete(t)
    await session.flush()
    return n


async def will_revive(session: AsyncSession, tenant: Tenant, form: str, rows: dict[tuple, dict]) -> int:
    """How many hidden entries a file would bring back (``rows``: its table rows by key), for the 검증 step."""
    n = 0
    if form == "1":
        records = (await session.execute(select(ExemptionRecord.indicator, ExemptionRecord.student_no,
                                                ExemptionRecord.status).where(
            ExemptionRecord.tenant_id == tenant.id))).all()
        live = {(i, no) for i, no, status in records if status != CLAIM_HIDDEN}
        n = sum(1 for i, no, status in records if status == CLAIM_HIDDEN and (no,) in rows and (i, no) not in live)
    if form in TYPED_MODELS:
        for t in await _hidden_inputs(session, tenant, form):
            row = rows.get(_key_of(t))
            if row is not None:
                n += not row.get("is_claim") if t.field == CLAIM_FIELD else row.get(_column(form, t.field)) is None
    return n


async def hidden_claims(session: AsyncSession, tenant: Tenant, indicator: str) -> list[dict]:
    """The "대상 아님" 소명 of one indicator, for the 소명 screen."""
    labels = ROW_CLAIM_REASONS.get(indicator) or CLAIM_CODES[indicator]
    out = [{"student_no": r.student_no, "place": None, "text": labels.get(r.code) or f"소명 유형 {r.code}",
            "memo": r.other_reason}
           for r in await session.scalars(select(ExemptionRecord).where(
               ExemptionRecord.tenant_id == tenant.id, ExemptionRecord.indicator == indicator,
               ExemptionRecord.status == CLAIM_HIDDEN).order_by(ExemptionRecord.student_no))]
    for source, of in ROW_CLAIM_INDICATOR.items():
        if of == indicator:
            out += [{"student_no": t.student_no, "place": t.semester or t.program_id,
                     "text": labels.get(t.value["reason"]) or "소명 사유 미입력", "memo": t.value["memo"]}
                    for t in await _hidden_inputs(session, tenant, source) if t.field == CLAIM_FIELD]
    return out


async def hidden_inputs(session: AsyncSession, tenant: Tenant) -> list[dict]:
    """The "대상 아님" 보완 입력, for that screen."""
    return [{"source": t.source, "field": t.field, "student_no": t.student_no, "semester": t.semester,
             "program_id": t.program_id, "value": t.value}
            for t in await _hidden_inputs(session, tenant) if t.field != CLAIM_FIELD]


# ───────────── undo ─────────────


@dataclass
class Plan:
    undo: UploadUndo
    batch: UploadBatch
    doc: dict
    now: dict
    rows: dict[str, list[dict]] = field(default_factory=dict)  # table → its rows after the undo
    dropped: list[str] = field(default_factory=list)  # 학번 the file added to the roster
    restored: list[str] = field(default_factory=list)  # 학번 the file dropped from it
    kept_claims: int = 0
    kept_inputs: int = 0
    hide_claims: list[uuid.UUID] = field(default_factory=list)  # exemption_records
    hide_row_claims: list[tuple[tuple, dict]] = field(default_factory=list)  # (row key, the row now)
    hide_inputs: list[SupplementInput] = field(default_factory=list)
    hidden_nos: set[str] = field(default_factory=set)


def _edits(filed: dict, now: dict) -> dict:
    """What was changed on a screen since the file: a 소명 counts as one thing with its 사유 and 메모."""
    out = {k: v for k, v in now.items() if k not in NOT_CONTENT and v != filed.get(k)}
    if any(k in out for k in ROW_CLAIM):
        out.update({k: now[k] for k in ROW_CLAIM})
    return out


def _content(rows: list[dict]) -> list[tuple]:
    return sorted((tuple(r.get(k) for k in CLAIM_CONTENT) for r in rows), key=repr)


def _by(rows: list[dict], *key: str) -> dict[tuple, list[dict]]:
    out: dict[tuple, list[dict]] = {}
    for r in rows:
        out.setdefault(tuple(r[k] for k in key), []).append(r)
    return out


def _merge_claims(p: Plan) -> None:
    """form (2) / (8): a student's 소명 typed since the file stays; the others go back."""
    key = ("indicator", "student_no")
    before, filed, now = (_by(d["exemption_records"], *key) for d in (p.doc["before"], p.doc["after"], p.now))
    out = []
    for k in dict.fromkeys([*before, *filed, *now]):
        b, f, n = before.get(k, []), filed.get(k, []), now.get(k, [])
        if _content(n) == _content(f):
            out += b
        elif not n:  # taken off on the screen: off, unless the file had replaced another one
            out += [] if _content(b) == _content(f) else b
        else:
            out += n
            p.kept_claims += 1
    p.rows["exemption_records"] = out


def _merge_rows(p: Plan, name: str, key: tuple[str, ...], typed: list[SupplementInput]) -> None:
    form = p.undo.form
    of = lambda r: tuple(r[k] for k in key)  # noqa: E731
    filed = {of(r): r for r in p.doc["after"][name]}
    now = {of(r): r for r in p.now[name]}
    out, done, edits = [], set(), {}
    for b in p.doc["before"][name]:
        k = of(b)
        done.add(k)
        if k in now and k not in filed:
            out.append(now[k])  # added on a screen since
        elif k in now:
            edits[k] = _edits(filed[k], now[k])
            out.append({**b, **edits[k]})
        else:
            out.append(b)
    for k, n in now.items():
        if k in done:
            continue
        if k not in filed:
            out.append(n)
        elif form in ROW_CLAIM_INDICATOR and n["is_claim"] and "is_claim" in _edits(filed[k], n):
            p.hide_row_claims.append((k, n))
    p.rows[name] = out
    p.kept_claims += sum(1 for e in edits.values() if e.get("is_claim"))
    stays = {of(r) for r in out}
    for t in typed:
        k = _key_of(t)
        if k not in now or now[k][_column(form, t.field)] != t.value:
            continue  # an earlier upload had replaced it
        if k not in stays:
            p.hide_inputs.append(t)
        elif _column(form, t.field) in edits.get(k, {}):
            p.kept_inputs += 1


async def _plan(session: AsyncSession, tenant: Tenant, *, lock: bool = False) -> Plan:
    query = select(UploadUndo).where(UploadUndo.tenant_id == tenant.id)
    u = await session.scalar(query.with_for_update() if lock else query)
    if u is None:
        raise UndoError("되돌릴 업로드가 없습니다. 가장 최근 업로드 1건만 되돌릴 수 있습니다")
    doc = json.loads(gzip.decompress(u.content))
    p = Plan(u, await session.get(UploadBatch, u.batch_id), doc,
             await capture(session, tenant, u.form, nos=doc["nos"]))
    if u.form in CLAIM_FORMS:
        _merge_claims(p)
    if u.form in FORM_TABLES:
        name, key = FORM_TABLES[u.form]
        if key is None:
            p.rows[name] = doc["before"][name]
        else:
            typed = list(await session.scalars(select(SupplementInput).where(
                SupplementInput.tenant_id == tenant.id, SupplementInput.source == u.form,
                SupplementInput.hidden.is_(False)))) if u.form in TYPED_MODELS else []
            _merge_rows(p, name, key, typed)
    if u.form == "1":
        was, will = ({r["student_no"] for r in rows} for rows in (p.now["students"], p.rows["students"]))
        p.dropped, p.restored = sorted(was - will), sorted(will - was)
        old = _by(doc["claims"], "indicator", "student_no")  # there before the file, when the student was not on the roster
        for k, rows in _by(await _claims_of(session, tenant, p.dropped), "indicator", "student_no").items():
            if _content(rows) != _content(old.get(k, [])):
                p.hide_claims += [uuid.UUID(r["id"]) for r in rows]
                p.hidden_nos.add(k[1])
    p.hidden_nos |= {k[0] for k, _ in p.hide_row_claims} | {t.student_no for t in p.hide_inputs if t.student_no}
    return p


async def _previous(session: AsyncSession, tenant: Tenant, batch: UploadBatch) -> UploadBatch | None:
    """The upload whose data comes back."""
    if not (batch.meta or {}).get("form"):
        return None  # the visa file merges: no single file holds the data before it
    return await session.scalar(select(UploadBatch).where(
        UploadBatch.tenant_id == tenant.id, UploadBatch.id != batch.id, UploadBatch.template_code == batch.template_code,
        UploadBatch.meta["undone"].astext.is_(None),
        UploadBatch.uploaded_at < batch.uploaded_at).order_by(UploadBatch.uploaded_at.desc()).limit(1))


async def _body(session: AsyncSession, tenant: Tenant, p: Plan) -> dict:
    count = lambda d: sum(len(rows) for rows in d.values())  # noqa: E731
    now, back = count(p.now), count(p.rows)
    before = await _previous(session, tenant, p.batch)
    unit = {"1": "명", "2": "건", "3": "명", "8": "건"}.get(p.undo.form, "행")
    lines = []
    if p.undo.form == "1":
        linked_n = count(p.doc["linked"])
        if p.dropped:
            lines.append(f"이 파일로 추가된 학생 {len(p.dropped)}명이 명단에서 빠집니다")
        if p.restored:
            lines.append(f"이 파일로 삭제된 학생 {len(p.restored)}명이 돌아옵니다"
                         + (f" (등록금·언어성적 등 기록 {linked_n}건 포함)" if linked_n else ""))
    hidden_claims_n, hidden_inputs_n = len(p.hide_claims) + len(p.hide_row_claims), len(p.hide_inputs)
    if p.kept_claims or p.kept_inputs:
        lines.append(f"업로드 뒤에 입력한 소명 {p.kept_claims}건 · 보완 입력 {p.kept_inputs}건은 그대로 남습니다")
    if hidden_claims_n or hidden_inputs_n:
        lines.append(f"되돌리면 명단이나 양식에 없게 되는 소명 {hidden_claims_n}건 · 보완 입력 {hidden_inputs_n}건은 지우지 않고 "
                     "\"대상 아님\"으로 숨깁니다. 같은 학생이나 행을 다시 올리면 다시 쓰입니다")
    return {
        "batch_id": str(p.batch.id), "form": p.undo.form, "file_name": (p.batch.meta or {}).get("file_name") or "",
        "datetime": kst_text(p.batch.uploaded_at), "uploader": p.batch.uploader or "",
        "previous": {"file_name": (before.meta or {}).get("file_name") or "", "datetime": kst_text(before.uploaded_at)}
        if before is not None else None,
        "now": now, "back": back, "unit": unit,
        "summary": f"지금 {now}{unit}이 업로드 직전의 {back}{unit}으로 돌아갑니다" if back or p.undo.form == "3"
        else f"지금 {now}{unit}이 지워집니다 (업로드 직전에는 이 양식의 자료가 없었습니다)",
        "lines": lines, "students_out": len(p.dropped), "students_back": len(p.restored),
        "kept": {"claims": p.kept_claims, "supplements": p.kept_inputs},
        "hidden": {"claims": hidden_claims_n, "supplements": hidden_inputs_n,
                   "student_nos": sorted(p.hidden_nos)[:LISTED]},
    }


async def preview(session: AsyncSession, tenant: Tenant) -> dict:
    return await _body(session, tenant, await _plan(session, tenant))


async def undo(session: AsyncSession, tenant: Tenant, batch_id: uuid.UUID, user=None) -> dict:
    """Undo the last upload; ``batch_id`` is the one the user confirmed, so a newer upload is never undone unseen."""
    p = await _plan(session, tenant, lock=True)
    if p.batch.id != batch_id:
        raise UndoError("그 사이에 새 업로드가 있었습니다. 이력을 다시 확인하세요")
    body = await _body(session, tenant, p)
    for name, rows in p.rows.items():
        table = _table(name)
        if name == "students":
            await _put_students(session, tenant, rows)
            continue
        where = _scope(table, tenant)
        if p.doc["nos"] is not None:
            where.append(table.c.student_no.in_(p.doc["nos"]))
        if name == "exemption_records":
            where += [table.c.indicator.in_(CLAIM_FORMS[p.undo.form]), table.c.status != CLAIM_HIDDEN]
        await session.execute(delete(table).where(*where))
        await _insert(session, table, rows)
    for name, rows in (p.doc.get("linked") or {}).items():
        await _insert(session, _table(name), rows)
    written = {*p.rows, *(p.doc.get("linked") or {})}
    for obj in list(session):  # rows written past the ORM: read them again
        if obj.__tablename__ in written:
            session.expire(obj)
    await _typed_back(session, tenant, p)
    await _hide(session, tenant, p, user)
    if p.undo.form == "1":
        await revive_claims(session, tenant)  # of a student who is back

    batch = await session.get(UploadBatch, batch_id)
    batch.meta = {**(batch.meta or {}), "undone": {"at": now_utc().isoformat(),
                                                   "by": str(user.id) if user is not None else None}}
    await session.execute(delete(UploadUndo).where(UploadUndo.tenant_id == tenant.id))
    session.add(AuditLog(tenant_id=tenant.id, actor_user_id=getattr(user, "id", None), action="UPLOAD_UNDO",
                         target_type="upload_batches", target_id=str(batch_id),
                         meta={k: body[k] for k in ("form", "file_name", "now", "back", "students_out",
                                                    "students_back", "kept", "hidden")}))
    await session.flush()
    return {**body, "ieqas": await recalculate_quietly(session, tenant.id)}


async def _typed_back(session: AsyncSession, tenant: Tenant, p: Plan) -> None:
    """The 보완 입력 records the file had replaced, unless the same cell was typed again since."""
    kept = p.doc.get("typed") or []
    if not kept:
        return
    t = SupplementInput.__table__
    cell = ("field", "student_no", "semester", "program_id")
    now = set((await session.execute(select(*(t.c[c] for c in cell)).where(
        *_scope(t, tenant), t.c.source == p.undo.form))).tuples())
    await _insert(session, t, [r for r in kept if tuple(r[c] for c in cell) not in now])


async def _put_students(session: AsyncSession, tenant: Tenant, rows: list[dict]) -> None:
    """In place: deleting a student deletes their records of every form."""
    table = Student.__table__
    nos = [r["student_no"] for r in rows]
    await session.execute(delete(table).where(
        *_scope(table, tenant), *([table.c.student_no.not_in(nos)] if nos else [])))
    if rows:
        stmt = pg_insert(table)
        await session.execute(stmt.on_conflict_do_update(constraint="uq_students_tenant_no", set_={
            k: getattr(stmt.excluded, k) for k in rows[0]
            if k in table.c and k not in ("id", "tenant_id", "eval_year", "student_no")}),
            [_typed(table, r) for r in rows])


async def _hide(session: AsyncSession, tenant: Tenant, p: Plan, user) -> None:
    if p.hide_claims:
        for r in await session.scalars(select(ExemptionRecord).where(ExemptionRecord.id.in_(p.hide_claims))):
            r.status = CLAIM_HIDDEN
    if p.hide_inputs:
        for t in await session.scalars(select(SupplementInput).where(
                SupplementInput.id.in_([t.id for t in p.hide_inputs]))):
            t.hidden = True
            flag_modified(t, "updated_at")
    if p.hide_row_claims:
        form = p.undo.form
        where = SupplementInput.semester if form == "6" else SupplementInput.program_id
        old = {_key_of(t): t for t in await session.scalars(select(SupplementInput).where(
            SupplementInput.tenant_id == tenant.id, SupplementInput.source == form,
            SupplementInput.field == CLAIM_FIELD,
            tuple_(SupplementInput.student_no, where).in_([k for k, _ in p.hide_row_claims])))}
        for k, row in p.hide_row_claims:
            t = old.get(k)
            if t is None:
                t = SupplementInput(tenant_id=tenant.id, source=form, field=CLAIM_FIELD, student_no=k[0],
                                    **{where.key: k[1]})
                session.add(t)
            t.value = {"reason": row["claim_reason"], "memo": row["claim_memo"]}
            t.hidden, t.updated_by = True, getattr(user, "id", None)
    await session.flush()
