"""IEQAS v2.3 official forms in the upload wizard (WO-02, 04~07, 17, 19; decisions #39, #57~).

Forms (1)(2)(4)–(9) use the core's form definitions (``ieqas.uploads.forms``) plus a few CMS columns.
``analyze`` (the 검증 step) writes nothing; ``commit`` (확정) replaces the form's data for the school.

What the CMS adds around the core reader:
- column mapping: alias matching, then the mapping saved for the file's header shape (X-01) or the one
  saved on 열 연결 확인·수정. Mapping form (6)'s To-semester columns reads the file wide (X-02);
- checks that need stored data: 학번 not in form (1), 프로그램ID not in form (9), tuition exclusion reasons;
- 집계 대조 (WO §8, upload stage): the school's own totals against the roster recount, with a reason;
- U-18: whether form (6)'s amount column holds 고지액 or 납부액.

Form (1) is applied in place by 학번 (students keep their id, so visa, counseling and other CMS records
stay); students missing from the file are deleted with their records, and the preview says how many.
Form (3) 체류만료일·비자 keeps the old merge upload (api/services/upload.py).

Before 확정 the 검증 step says what the replacement does (WO-U1: "기존 N행이 지워지고 새 파일 M행으로 바뀝니다")
and warns when rows drop by 30% or more, form (1) deletes students, 소명 typed on the 소명 screen would be
replaced, or the file holds the same data as the upload now applied (WO-U2, a fingerprint of the read rows).
A warned upload is confirmed only with ``acknowledged`` (decision #128).
"""

from __future__ import annotations

import hashlib
import io
import json
import re
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.services import ieqas_vocab as vocab
from api.services import ieqas_undo as undo
from api.timefmt import kst_text, now_utc
from api.services.ieqas_recalc import (
    context_for,
    load_dept_map,
    load_ruleset,
    load_students,
    recalculate_quietly,
)
from api.services.upload import header_fingerprint
from ieqas.calc.missing import FIELD_LABELS
from ieqas.calc.tuition import TuitionRecordIn, classify_records
from ieqas.core.decimal_utils import won_to_thousand
from ieqas.core.terms import normalize_term, term_label
from ieqas.domain import (
    CLAIM_HIDDEN,
    CLAIM_SOURCE_MANUAL,
    CLAIM_SOURCE_UPLOAD,
    GRADE_LETTERS,
    ROW_CLAIM_REASONS,
    Indicator,
    TestFamily,
)
from ieqas.settings import UPLOAD_ROW_LIMIT
from ieqas.uploads import values as V
from ieqas.uploads.connect import Link, better_form, review, to_check
from ieqas.uploads.forms import FORMS, VISA_SPEC, Column, FormSpec, for_year
from ieqas.uploads.reader import (
    PART_FROM,
    PART_TO,
    Located,
    ParsedRow,
    UploadError,
    is_wide,
    data_rows,
    lacks_terms,
    locate_in,
    missing_required,
    normalize_header,
    parse_table,
    read_tables,
)
from ieqas.uploads.templates import spec_workbook
from models.domain import (
    AttendanceRecord,
    IllegalStayConfirmation,
    LawEducationCompletion,
    LawEducationSession,
    Student,
    TuitionRecord,
)
from database import Base
from models.foundation import AuditLog, Tenant
from models.ieqas import ExemptionRecord, LanguageScore, SupplementInput
from models.operations import UploadBatch, UploadMappingProfile

CLAIM_MARK = "소명"


def note_claim(indicator: str, note: str | None) -> dict:
    """The 소명 of a form (6) / (7) row from its 비고. '소명자' marks it; a 사유 and memo written after it are read
    too: '소명자: 기준일 이후 납부 (10.14 완납)', the text the 명단 download writes."""
    text = (note or "").strip()
    if CLAIM_MARK not in text:
        return {"is_claim": False, "claim_reason": None, "claim_memo": None}
    rest = re.sub(r"^소명자?\s*[:：]?\s*", "", text)
    reason = next((k for k, label in ROW_CLAIM_REASONS[indicator].items() if rest.startswith(label)), None)
    if reason is not None:
        rest = rest[len(ROW_CLAIM_REASONS[indicator][reason]):].strip()
        if rest.startswith("(") and rest.endswith(")"):
            rest = rest[1:-1]
        rest = rest.lstrip(":：,- ")
    return {"is_claim": True, "claim_reason": reason, "claim_memo": rest.strip() or None}
MAX_ROWS_RETURNED = 500
MAX_ERRORS_RETURNED = 100
AMOUNT_BILLED, AMOUNT_PAID = "billed", "paid"  # U-18
FILE_NAME_MAX = 200
MAX_DELETED_LISTED = 500  # students the 확인 card can list by name
AMOUNT_UNCLEAR = ("납입액", "납부액")  # a 고지액 column with such a header must be confirmed as 감면 전 (WO-V8)
INSERT_CHUNK = 1000


class ConfirmBlocked(ValueError):
    """The file was read but cannot be confirmed (row errors, 집계 차이 without a reason, missing columns)."""


class NeedsAcknowledgement(ValueError):
    """The 검증 step warned about the replacement (WO-U1/U2) and the confirm did not say it was seen."""


DROP_WARN_PCT = 30  # WO-U1: warn when the form's rows drop by this many percent or more


# ───────────── form definitions ─────────────


def _email(value) -> str | None:
    s = V.text(value)
    if s is None:
        return None
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", s):
        raise ValueError(f"이메일 형식이 아닙니다: {s}")
    return s


_CMS_HELP = "SettleOn 학생관리용 (선택)"
# Form (1): the CMS keeps contact and advisor details for its student, visa and notification screens.
CMS_STUDENT_COLUMNS = (
    Column("major", "전공", ("전공",), help=_CMS_HELP),
    Column("grade_year", "학년", ("학년",), V.to_int, help=_CMS_HELP),
    Column("visa_type", "비자유형", ("비자유형", "비자"), help=_CMS_HELP),
    Column("advisor_professor", "지도교수", ("지도교수", "담당교수"), help=_CMS_HELP),
    Column("staff_manager", "담당자", ("담당자",), help=_CMS_HELP),
    Column("email", "이메일", ("이메일", "email"), _email, help=_CMS_HELP),
    Column("phone", "연락처", ("연락처", "전화번호", "휴대전화"), help=_CMS_HELP),
    Column("note", "비고", ("비고",), help=_CMS_HELP),
)
CMS_STUDENT_KEYS = tuple(c.key for c in CMS_STUDENT_COLUMNS)

def _cms_spec(code: str) -> FormSpec:
    spec = FORMS[code]
    columns = spec.columns + (CMS_STUDENT_COLUMNS if code == "1" else ())
    unique = spec.unique or (("student_no",) if code == "5" else ())  # one 불법체류 확인 per student (DB key)
    return replace(spec, columns=columns, unique=unique)


@dataclass(frozen=True)
class OfficialForm:
    code: str  # the form number, "1"…"9"
    slug: str  # URL slug, unchanged from the old wizard
    template_code: str  # upload_batches / mapping profiles key, unchanged from the old wizard
    display: tuple[str, ...]  # columns shown in the row table
    roster: str = "error"  # 학번 not in form (1): "error" (the table needs the student), "warning", "none"
    after: tuple[str, ...] = ("1",)  # forms to upload first (WO-H13)

    @property
    def spec(self) -> FormSpec:
        return SPECS[self.code]


SPECS = {code: _cms_spec(code) for code in ("1", "2", "4", "5", "6", "7", "8", "9")}
OFFICIAL_FORMS = {
    f.slug: f
    for f in (
        OfficialForm("1", "student-info", "STUDENT_INFO",
                     ("student_no", "name", "program_level", "admission_kind", "admission_term", "enrollment_status"),
                     roster="none", after=()),
        OfficialForm("2", "topik", "TOPIK", ("student_no", "scope", "test", "test_date", "claim_code")),
        OfficialForm("4", "attendance", "ATTENDANCE", ("student_no", "attendance_rate", "gpa", "term")),
        OfficialForm("5", "illegal-stay", "ILLEGAL_STAY", ("student_no", "name", "confirmed_on", "staff")),
        OfficialForm("6", "tuition", "TUITION",
                     ("student_no", "semester", "billed_amount", "paid_date", "scholarship_amount", "scholarship_type")),
        OfficialForm("7", "law-education", "LAW_EDU", ("student_no", "program_id", "completed", "note"),
                     after=("1", "9")),
        OfficialForm("8", "dropout", "DROPOUT", ("student_no", "term", "claim_code", "other_reason"),
                     roster="warning"),
        OfficialForm("9", "law-session", "LAW_SESSION",
                     ("program_id", "name", "edu_date", "minutes", "topic_required_included"), roster="none",
                     after=()),
    )
}
# Forms whose confirm also replaces 소명 rows (they may have been entered on the 소명 screen too).
CLAIM_INDICATORS = {"2": (str(Indicator.LANG_NEW), str(Indicator.LANG_ENROLLED)), "8": (str(Indicator.DROPOUT),)}


ROW_CLAIM_MODELS = {"6": TuitionRecord, "7": LawEducationCompletion}  # 소명 is a flag on the form's own rows


VISA_SLUG = "visa"
SLUGS = {**{f.code: f.slug for f in OFFICIAL_FORMS.values()}, "3": VISA_SLUG}


def form_name(code: str) -> str:
    return f"({code}) {(VISA_SPEC if code == '3' else SPECS[code]).title}"


def official_form(slug: str) -> OfficialForm | None:
    return OFFICIAL_FORMS.get(slug)


def describe_forms(year: int) -> list[dict]:
    """Every official form for the wizard, for a 평가연도: columns of the blank form, and the wide-layout columns."""
    out = []
    for f in OFFICIAL_FORMS.values():
        spec = for_year(f.spec, year)
        out.append({
            "code": f.code, "slug": f.slug, "title": spec.title, "description": spec.description,
            "columns": [{"key": c.key, "header": c.header, "required": c.required, "help": c.help,
                         "note": c.note, "choices": list(c.choices)} for c in spec.columns if c.in_template],
            "wide_columns": [{"key": c.key, "header": c.header, "of": c.wide_of} for c in spec.columns if c.wide_of],
            "amount_basis": f.code == "6", "after": list(f.after),
        })
    return out


def template_bytes(form: OfficialForm, year: int, draft: bool = False) -> bytes:
    return spec_workbook(form.spec, UPLOAD_ROW_LIMIT, year, draft)


# ───────────── analysis ─────────────


@dataclass
class RowCheck:
    """A parsed row plus what the stored data says about it."""

    parsed: ParsedRow
    result: str = ""  # 정상 | 경고 | 오류 | 집계 제외 | 소명자
    reasons: list[str] = field(default_factory=list)  # why a tuition row is not counted
    included_before: bool | None = None
    included_after: bool | None = None
    billed: int = 0  # tuition: 고지액 and the scholarship the classifier counted (won)
    scholarship: int = 0
    missing: list[str] = field(default_factory=list)  # 미입력 items (WO-18): fill in after confirming
    optional: list[str] = field(default_factory=list)  # blank items read one way, e.g. 납부방식 = 완납

    @property
    def values(self) -> dict:
        return self.parsed.values


@dataclass
class Analysis:
    form: OfficialForm
    located: Located
    mapping: dict[str, int]
    fingerprint: str
    profile_applied: bool
    explicit_mapping: bool
    options: dict
    missing_columns: list[str] = field(default_factory=list)
    rows: list[RowCheck] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    aggregate: dict | None = None
    preview: dict = field(default_factory=dict)
    replace: dict = field(default_factory=dict)  # WO-U1/U2: what 확정 replaces, warnings, whether to acknowledge
    file_sha256: str = ""
    file_name: str = ""
    terms: dict | None = None  # {"from", "to", "choices"} when a wide file does not say its semesters (WO-M2)
    links: dict[str, Link] = field(default_factory=dict)  # WO-H9: every item's column, looked at once more
    unmapped: list[str] = field(default_factory=list)  # items the user (or the saved mapping) left without a column
    other_form: dict | None = None  # WO-H10: the form this file looks like, when it is not the chosen one
    first: list[dict] = field(default_factory=list)  # WO-H13: forms to upload before this one
    amount_check: dict | None = None  # WO-V8: {"header", "confirmed"} when the 고지액 column is named 납입액/납부액

    @property
    def error_rows(self) -> list[RowCheck]:
        return [r for r in self.rows if r.parsed.errors]

    @property
    def valid_rows(self) -> list[RowCheck]:
        return [r for r in self.rows if not r.parsed.errors]

    @property
    def blockers(self) -> list[str]:
        out = []
        if self.missing_columns:
            out.append(f"필수 열이 없습니다: {', '.join(self.missing_columns)} (열 연결 확인·수정에서 열을 고르세요)")
        if self.error_rows:
            out.append(f"오류 {len(self.error_rows)}행이 있어 확정할 수 없습니다")
        if self.form.code == "1" and not self.missing_columns and not self.rows:
            out.append("학생이 한 명도 없습니다")
        if self.amount_check and not self.amount_check["confirmed"]:
            out.append(f'파일의 "{self.amount_check["header"]}" 열이 감면 전 금액인지 확인이 필요합니다')
        if self.aggregate and self.aggregate["differences"] and not self.aggregate.get("reason"):
            out.append(f"집계 차이 {self.aggregate['differences']}건: 사유를 입력해야 확정할 수 있습니다")
        return out


def _locate(tables: list[tuple[str, list[list]]], spec: FormSpec) -> Located:
    """Header by alias; a file that matches nothing gets its first non-blank row as header (mapped by hand)."""
    try:
        return locate_in(tables, spec)
    except UploadError:
        sheet, table = tables[0]
        idx = next((i for i, r in enumerate(table) if any(v not in (None, "") for v in r)), None)
        if idx is None:
            raise UploadError("파일에 내용이 없습니다") from None
        return Located(sheet, table, idx, {}, [])


async def _profile(session: AsyncSession, tenant: Tenant, form: OfficialForm, fingerprint: str):
    return await session.scalar(select(UploadMappingProfile).where(
        UploadMappingProfile.tenant_id == tenant.id,
        UploadMappingProfile.template_code == form.template_code,
        UploadMappingProfile.header_fingerprint == fingerprint,
    ))


def other_form(tables: list[tuple[str, list[list]]], chosen: FormSpec) -> dict | None:
    """"이 파일은 ○○ 양식 같습니다" (WO-H10): said only, the upload is not stopped."""
    found = better_form(tables, chosen, (*SPECS.values(), VISA_SPEC))
    if found is None:
        return None
    best, now = found
    return {"form": best.code, "slug": SLUGS[best.code], "name": form_name(best.code), "matched": best.matched,
            "columns": best.columns, "chosen": form_name(chosen.code), "chosen_matched": now.matched}


async def visa_notes(session: AsyncSession, tenant: Tenant, content: bytes, file_name: str, by_hand: bool) -> dict:
    """What the 검증 of form (3) also says: another form's file, and 명단 to upload first."""
    try:
        tables = read_tables(content, file_name)
    except UploadError:
        tables = []
    rows = sum(1 for _ in data_rows(*(lambda f: (f.table, f.header_idx))(_locate(tables, VISA_SPEC)))) if tables else 0
    return {"other_form": other_form(tables, VISA_SPEC) if tables and not by_hand else None,
            "first": [] if not rows or await _roster(session, tenant) else [first_form("1", "3", "학번", rows, rows)]}


async def save_profile(session: AsyncSession, tenant: Tenant, form: OfficialForm, fingerprint: str,
                       mapping: dict[str, int | None], name: str | None = None) -> None:
    stmt = pg_insert(UploadMappingProfile).values(
        tenant_id=tenant.id, template_code=form.template_code, header_fingerprint=fingerprint, mapping=mapping,
        name=name,
    )
    await session.execute(stmt.on_conflict_do_update(
        constraint="uq_upload_mapping_profile", set_={"mapping": mapping, "name": name, "updated_at": func.now()}))


def _apply_mapping(auto: dict[str, int], override: dict, spec: FormSpec, width: int, strict: bool) -> dict[str, int]:
    """``override`` = {column key: column index | None (do not map)} on top of alias matching.

    A mapping sent from the mapping step is checked strictly; a saved one only contributes what still fits. A column
    given to two items on purpose stays with both (WO-H9 warns about it); one matched by name gives way.
    """
    known = {c.key for c in spec.columns}
    out = dict(auto)
    for key, idx in override.items():
        if key not in known:
            if strict:
                raise UploadError(f"알 수 없는 열입니다: {key}")
            continue
        if idx is None:
            out.pop(key, None)
            continue
        if not isinstance(idx, int) or isinstance(idx, bool) or not 0 <= idx < width:
            if strict:
                raise UploadError(f"열 번호가 범위를 벗어났습니다: {key} → {idx}")
            continue
        for other in [k for k, v in out.items() if v == idx and k != key and override.get(k) != idx]:
            out.pop(other)  # one file column feeds one field
        out[key] = idx
    return out


def _mapping_info(a: Analysis) -> dict:
    """What 열 연결 확인·수정 shows: every file column with samples, every field with its current column."""
    spec = a.form.spec
    fields = [{"field": c.key, "label": c.header, "required": c.required, "kind": "wide" if c.wide_of else "str",
               "matched": a.mapping.get(c.key), **asdict(a.links[c.key])} for c in spec.columns]
    return {"checks": to_check(a.links), "header_row": a.located.header_idx + 1, "fingerprint": a.fingerprint,
            "profile_applied": a.profile_applied, **a.located.describe(), "fields": fields,
            "wide": is_wide(spec, a.mapping)}


def _tuition_in(row_no: int, v: dict) -> TuitionRecordIn:
    return TuitionRecordIn(
        row_no=row_no, student_no=v["student_no"], semester=v["semester"], billed_amount=v.get("billed_amount"),
        paid_date=v.get("paid_date"), payment_method=v.get("payment_method"),
        refunded_or_leave=bool(v.get("refunded_or_leave")), scholarship_amount=v.get("scholarship_amount") or 0,
        scholarship_type=v.get("scholarship_type"), scholarship_paid_date=v.get("scholarship_paid_date"),
        note=v.get("note"), **note_claim(Indicator.TUITION, v.get("note")), refunded=v.get("refunded"),
        returned_on=v.get("returned_on"), scholarship_confirmed=v.get("scholarship_confirmed"),
        scholarship_settled=v.get("scholarship_settled"), paid_amount=v.get("paid_amount"),
    )


async def _roster(session: AsyncSession, tenant: Tenant) -> set[str]:
    return set(await session.scalars(select(Student.student_no).where(
        Student.tenant_id == tenant.id, Student.course_type == tenant.course_type)))


def upload_first(code: str) -> str:
    return f"먼저 양식 {form_name(code)}{'를' if code == '1' else '을'} 올려 주세요"


def first_form(first: str, code: str, key: str, rows: int, total: int, *, blocks: bool = True) -> dict:
    """WO-H13: the form to upload before this one, why, and where the button goes."""
    if blocks:
        this = f"({code}){'을' if code in '3678' else '를'}"
        same = f"{total}행 모두 같은 사유입니다" if rows == total else f"{total}행 중 {rows}행이 같은 사유입니다"
        detail = f"{key}{'가' if key.endswith('ID') else '이'} ({first})에 없어 {this} 확정할 수 없습니다. {same}."
    else:
        detail = f"({first})이 없으면 {key}을 확인할 수 없습니다. 확정은 할 수 있습니다."
    return {"form": first, "slug": SLUGS[first], "message": f"{upload_first(first)}.", "detail": detail, "blocks": blocks}


async def _enrich(session: AsyncSession, tenant: Tenant, a: Analysis) -> None:
    code, rows = a.form.code, a.rows
    roster = await _roster(session, tenant)
    if code == "1":
        dept_map = set(await load_dept_map(session, tenant))
        for r in rows:
            v = r.values
            if v.get("field_group") is None and v.get("department") and v["department"] not in dept_map:
                r.parsed.warnings.append("계열 없음: 학과→계열 매핑에 학과를 추가하세요")
        in_file = {r.values["student_no"] for r in a.valid_rows if r.values.get("student_no")}
        gone = roster - in_file
        a.preview = {"insert": len(in_file - roster), "update": len(in_file & roster), "delete": len(gone)}
        a.replace = {"kind": "students", "existing": len(roster), "incoming": len(in_file),
                     "deleted": len(gone), "linked_records": await _linked_records(session, tenant, gone),
                     "deleted_students": await _named(session, tenant, sorted(gone)[:MAX_DELETED_LISTED])}
        return

    if a.form.roster != "none":
        for r in rows:
            no = r.values.get("student_no")
            if no and no not in roster:
                message = f"학생 기본정보(양식 1)에 없는 학번: {no}"
                (r.parsed.errors if a.form.roster == "error" else r.parsed.warnings).append(message)
        if not roster and rows:
            a.first.append(first_form("1", code, "학번", len(rows), len(rows), blocks=a.form.roster == "error"))

    if code == "7":
        programs = set(await session.scalars(select(LawEducationSession.session_no).where(
            LawEducationSession.tenant_id == tenant.id)))
        unknown = [r for r in rows if r.values.get("program_id") and r.values["program_id"] not in programs]
        for r in unknown:
            pid = r.values["program_id"]
            r.parsed.errors.append(f"운영현황(양식 9)에 없는 프로그램ID: {pid}" if programs else
                                   f"{upload_first('9')} (프로그램ID: {pid})")
        if unknown:
            a.first.append(first_form("9", code, "프로그램ID", len(unknown), len(rows)))

    if code == "6":
        if a.options.get("amount_basis") == AMOUNT_PAID:
            for r in rows:
                r.values["paid_amount"] = r.values.get("billed_amount")
                r.values["billed_amount"] = None
        if a.options.get("amount_basis") == AMOUNT_PAID or a.amount_check:  # asked once for the file, not per row
            for r in rows:
                r.parsed.warnings = [w for w in r.parsed.warnings if "고지액(감면 전)으로 읽었습니다" not in w]
        valid = a.valid_rows
        if valid:
            rules = await load_ruleset(session, tenant)
            students = await load_students(session, tenant)
            classified = classify_records([_tuition_in(r.parsed.row_no, r.values) for r in valid], students,
                                          context_for(tenant, rules))
            for r, c in zip(valid, classified, strict=True):
                r.included_before, r.included_after, r.reasons = c.included_before, c.included_after, c.reasons
                r.billed, r.scholarship, r.missing = c.billed_amount, c.counted_scholarship, c.missing
                r.optional = c.optional
                r.parsed.warnings.extend(w for w in c.warnings if w not in r.parsed.warnings)

    manual = 0
    if code in CLAIM_INDICATORS:
        manual = await session.scalar(select(func.count()).select_from(ExemptionRecord).where(
            ExemptionRecord.tenant_id == tenant.id, ExemptionRecord.course_type == tenant.course_type,
            ExemptionRecord.indicator.in_(CLAIM_INDICATORS[code]), ExemptionRecord.status != CLAIM_HIDDEN,
            ExemptionRecord.source == CLAIM_SOURCE_MANUAL))

    reasons = 0
    if code in ROW_CLAIM_MODELS:
        model = ROW_CLAIM_MODELS[code]
        reasons = await session.scalar(select(func.count()).select_from(model).where(
            model.tenant_id == tenant.id, model.is_claim.is_(True), model.claim_reason.is_not(None)))

    existing = await _existing_count(session, tenant, code)
    a.preview = {"insert": len(a.valid_rows), "update": 0, "delete": existing}
    a.replace = {"kind": "rows", "existing": existing, "incoming": len(a.valid_rows), "manual_claims": manual,
                 "claim_reasons": reasons}
    if code == "2":  # one row can hold a score and a 소명: count records on both sides, not rows on one
        claims = await session.scalar(select(func.count()).select_from(ExemptionRecord).where(
            *_scope_where(ExemptionRecord, tenant), ExemptionRecord.indicator.in_(CLAIM_INDICATORS[code])))
        new = [v["_model"] for v in _models(a.form, tenant, a.valid_rows)]
        a.replace.update(kind="language", incoming=len(new), existing_claims=claims,
                         incoming_claims=new.count(ExemptionRecord))


async def _named(session: AsyncSession, tenant: Tenant, nos: list[str]) -> list[dict]:
    names = {no: name for no, name in await session.execute(select(Student.student_no, Student.name).where(
        Student.tenant_id == tenant.id, Student.student_no.in_(nos)))} if nos else {}
    return [{"student_no": no, "name": names.get(no) or ""} for no in nos]


async def _student_counts(session: AsyncSession, tenant: Tenant, a: Analysis) -> tuple[int, int] | None:
    """Students in the form's stored rows and in the file; None for a form without 학번 (운영현황)."""
    if a.form.code == "1":
        return a.replace["existing"], a.replace["incoming"]
    if not any(c.key == "student_no" for c in a.form.spec.columns):
        return None
    stored: set[str] = set()
    for model in _REPLACED[a.form.code]:
        stored.update(await session.scalars(select(model.student_no).where(*_scope_where(model, tenant)).distinct()))
    if a.form.code in CLAIM_INDICATORS:
        stored.update(await session.scalars(select(ExemptionRecord.student_no).where(
            *_scope_where(ExemptionRecord, tenant),
            ExemptionRecord.indicator.in_(CLAIM_INDICATORS[a.form.code])).distinct()))
    return len(stored), len({r.values["student_no"] for r in a.valid_rows})


async def _linked_records(session: AsyncSession, tenant: Tenant, gone: set[str]) -> int:
    """Rows that go with the students form (1) deletes: every table whose foreign key cascades from students."""
    if not gone:
        return 0
    nos, total = sorted(gone), 0
    for table in Base.metadata.sorted_tables:
        if not any(fk.referred_table.name == "students" for fk in table.foreign_key_constraints):
            continue
        for i in range(0, len(nos), 5000):
            total += await session.scalar(select(func.count()).select_from(table).where(
                table.c.tenant_id == tenant.id, table.c.eval_year == tenant.eval_year,
                table.c.student_no.in_(nos[i:i + 5000])))
    return total


# ───────────── replace notice (WO-U1, U2) ─────────────


def content_hash(a: Analysis) -> str:
    """Fingerprint of what the file says once read (WO-U2), so the same data saved again or under another name
    is still the same upload. Row order does not matter; the form and its options (e.g. 고지액/납부액) do."""
    rows = sorted(json.dumps(r.values, sort_keys=True, default=str, ensure_ascii=False) for r in a.rows)
    head = json.dumps({"form": a.form.code, "options": a.options}, sort_keys=True)
    return hashlib.sha256("\n".join([head, *rows]).encode("utf-8")).hexdigest()


async def _applied_batch(session: AsyncSession, tenant: Tenant, code: str) -> UploadBatch | None:
    """The upload now applied for a form: its latest confirm (a reset deletes the history with the data)."""
    return await session.scalar(select(UploadBatch).where(
        UploadBatch.tenant_id == tenant.id, UploadBatch.meta["form"].astext == code,
        UploadBatch.meta["undone"].astext.is_(None))
        .order_by(UploadBatch.uploaded_at.desc()).limit(1))


_TITLE_YEAR = re.compile(r"평가연도\s*(\d{4})")


async def _other_year(session: AsyncSession, tenant: Tenant, a: Analysis) -> str | None:
    """A warning when the file looks like another 평가연도's: the title of our blank form names the year (WO-Y5), and
    no row of form (6) is in a 산출 학기."""
    for row in a.located.table[:a.located.header_idx]:
        for cell in row:
            found = _TITLE_YEAR.search(str(cell)) if cell is not None else None
            if found and int(found[1]) != tenant.eval_year:
                return f"이 파일은 평가연도 {found[1]} 양식입니다. 지금은 평가연도 {tenant.eval_year}에 올리고 있습니다"
    terms = {r.values.get("semester") for r in a.rows} - {None} if a.form.code == "6" else set()
    if terms:
        counted = (await load_ruleset(session, tenant)).items("TUITION_SEMESTERS")
        if not terms & set(counted):
            return (f"파일의 학기({', '.join(term_label(t) for t in sorted(terms))})에 평가연도 {tenant.eval_year}의 산출 학기"
                    f"({', '.join(term_label(t) for t in counted)})가 없습니다. 평가연도를 확인하세요")
    return None


async def _replace_notice(session: AsyncSession, tenant: Tenant, a: Analysis) -> None:
    r = a.replace
    existing, incoming = r["existing"], r["incoming"]
    other_year = await _other_year(session, tenant, a)
    warnings: list[str] = [other_year] if other_year else []
    if r["kind"] == "students":
        r["summary"] = (f"기존 학생 {existing}명이 이 파일의 {incoming}명으로 바뀝니다 "
                        f"(새로 추가 {a.preview['insert']} · 갱신 {a.preview['update']} · 삭제 {r['deleted']})")
        if r["deleted"]:
            linked = f" (그 학생의 등록금·언어성적 등 기록 {r['linked_records']}건 포함)" if r["linked_records"] else ""
            warnings.append(f"파일에 없는 학생 {r['deleted']}명이 삭제됩니다{linked}")
    elif existing and r["kind"] == "language":
        old_claims, new_claims = r["existing_claims"], r["incoming_claims"]
        r["summary"] = (f"기존 언어성적 {existing - old_claims}건·소명 {old_claims}건이 지워지고 "
                        f"새 파일의 언어성적 {incoming - new_claims}건·소명 {new_claims}건으로 바뀝니다")
    elif existing:
        r["summary"] = f"기존 {existing}행이 지워지고 새 파일 {incoming}행으로 바뀝니다"
    else:
        r["summary"] = f"새 파일 {len(a.valid_rows)}행이 반영됩니다 (지금은 이 양식의 자료가 없습니다)"
    if existing and (existing - incoming) * 100 >= existing * DROP_WARN_PCT:
        drop = round((existing - incoming) * 100 / existing)
        warnings.append(f"{'건수가' if r['kind'] == 'language' else '행 수가'} {drop}% 줄어듭니다 ({existing} → {incoming}). 일부만 담긴 파일이 아닌지 확인하세요")
    if r.get("manual_claims"):
        warnings.append(f"소명 입력 화면에서 입력한 소명 {r['manual_claims']}건도 지워지고 이 파일의 소명으로 바뀝니다 "
                        "(증빙 파일은 유지)")
    if r.get("claim_reasons"):
        warnings.append(f"지금 입력된 소명 사유·메모 {r['claim_reasons']}건이 지워지고 이 파일의 비고 내용으로 바뀝니다 "
                        "(증빙 파일은 유지)")
    r["payment_unknown"] = sum(1 for row in a.rows if "payment_method" in row.optional)
    # shown only: nothing is lost by confirming, so it needs no checkbox
    r["notices"] = [f"납부방식 미입력 {r['payment_unknown']}건: 비어 있어 완납으로 보고 계산합니다. "
                    "분할·일부 납부는 확정 후 보완 입력에서 고치세요"] if r["payment_unknown"] else []
    r["notices"] += _blank_notices(a)
    r["supplements"] = await _replaced_supplements(session, tenant, a)
    if r["supplements"]:
        warnings.append(f"보완 입력값 {r['supplements']}건이 지워집니다")
    r["revived"] = await undo.will_revive(session, tenant, a.form.code, _keyed(tenant, a))
    if r["revived"]:
        r["notices"].append(f"되돌리기 뒤 \"대상 아님\"으로 숨겨 둔 소명·보완 입력 {r['revived']}건이 다시 쓰입니다")
    r["content_hash"] = content_hash(a)
    applied = await _applied_batch(session, tenant, a.form.code)
    r["file_name"] = a.file_name
    r["current"] = {"file_name": (applied.meta or {}).get("file_name") or "",
                    "datetime": kst_text(applied.uploaded_at)} if applied is not None else None
    r["students"] = await _student_counts(session, tenant, a)
    r["same_as"] = None
    if applied is not None and (applied.meta or {}).get("content_hash") == r["content_hash"]:
        r["same_as"] = {"datetime": kst_text(applied.uploaded_at), "uploader": applied.uploader or ""}
        warnings.append(f"이미 반영된 파일과 내용이 같습니다 ({r['same_as']['datetime']} {r['same_as']['uploader']} 업로드). "
                        "다시 반영하면 그 뒤 화면에서 고친 값(보완 입력·소명 입력)은 지워집니다")
    r["warnings"], r["needs_ack"] = warnings, bool(warnings)


# WO-H2: how a blank 환불여부, 장학금 구분, 지급확정 or 결산서 반영 is read now (ieqas/calc/tuition.py), until 기획 sets a rule
BLANK_READ_AS = {"refunded": ("환불여부", "환불 없음"), "scholarship_type": ("장학금 구분", "반영하지 않는 장학금"),
                 "scholarship_confirmed": ("지급확정", "지급 확정"), "scholarship_settled": ("결산서 반영", "결산서 반영")}


def _blank_notices(a: Analysis) -> list[str]:
    counts = {key: sum(1 for r in a.rows if key in r.missing) for key in BLANK_READ_AS}
    out = [f"{label} 미입력 {counts[key]}건: 비어 있어 {read_as}으로 봅니다"
           for key, (label, read_as) in BLANK_READ_AS.items() if counts[key]]
    return [*out, "위 빈칸은 확정 후 보완 입력에서 채울 수 있습니다. 채울 때까지 등록금 부담률 판정은 \"확정 불가\"입니다"] if out else []


def _keyed(tenant: Tenant, a: Analysis) -> dict[tuple, dict]:
    """The file's table rows by the key 보완 입력 and row 소명 use; {} for a form that has neither."""
    if a.form.code not in undo.TYPED_MODELS:
        return {}
    key = undo.TYPED_MODELS[a.form.code][1]
    rows = ([_student_row(tenant, r.values, ()) for r in a.valid_rows] if a.form.code == "1"
            else _models(a.form, tenant, a.valid_rows))
    return {tuple(v[k] for k in key): v for v in rows}


async def _replaced_supplements(session: AsyncSession, tenant: Tenant, a: Analysis) -> int:
    """How many values typed on 보완 입력 this file would change: still in the form's rows, and blank, different or
    without a row in the file."""
    from api.services.ieqas_supplement import FIELDS, _plain as plain  # it imports this module

    typed = (await session.scalars(select(SupplementInput).where(
        SupplementInput.tenant_id == tenant.id, SupplementInput.source == a.form.code,
        SupplementInput.field != undo.CLAIM_FIELD, SupplementInput.hidden.is_(False)))).all()
    if not typed:
        return 0
    model, key = undo.TYPED_MODELS[a.form.code]
    after = _keyed(tenant, a)
    before = {tuple(getattr(row, k) for k in key): row for row in await session.scalars(select(model).where(
        model.tenant_id == tenant.id))}
    changed = 0
    for t in typed:
        k = (t.program_id,) if a.form.code == "9" else (t.student_no, t.semester)[:len(key)]
        column = FIELDS[t.source][t.field][0]
        if k in before and plain(getattr(before[k], column)) == t.value:  # else an earlier upload replaced it
            changed += k not in after or plain(after[k][column]) != t.value
    return changed


def _result(r: RowCheck) -> str:
    if r.parsed.errors:
        return "오류"
    if r.missing:
        return "미입력"
    if r.included_after is False:
        return "집계 제외"
    if r.included_before is False and r.included_after:
        return "소명자"
    return "경고" if r.parsed.warnings else "정상"


def _aggregate(a: Analysis, entered: dict | None, reason: str | None) -> dict | None:
    """집계 대조 (WO §8): the form's 집계셀 are not linked to its roster, so recount and compare."""
    code = a.form.code
    if code == "6":
        counted = [r for r in a.valid_rows if r.included_before]
        computed = {
            "b": len(counted),
            "c": won_to_thousand(sum(r.billed for r in counted)),
            "d": won_to_thousand(sum(r.scholarship for r in counted)),
        }
        labels = {"b": "① 외국인 유학생 수", "c": "② 등록금 총액(천원)", "d": "③ 장학금 총액(천원)"}
    elif code == "7":
        done = [r for r in a.valid_rows if r.values.get("completed")]
        programs = sorted({r.values["program_id"] for r in done})
        computed = {p: len({r.values["student_no"] for r in done if r.values["program_id"] == p}) for p in programs}
        computed["total"] = len({r.values["student_no"] for r in done})
        labels = {**{p: f"참여학생수 · {p}" for p in programs}, "total": "소계 ② (중복 제외)"}
        for key in (entered or {}):
            labels.setdefault(str(key), f"참여학생수 · {key}")
            computed.setdefault(str(key), 0)
    else:
        return None
    entered = {str(k): v for k, v in (entered or {}).items() if v is not None}
    items = []
    for key, label in labels.items():
        typed = entered.get(key)
        diff = None if typed is None else int(typed) - computed[key]
        items.append({"key": key, "label": label, "entered": typed, "computed": computed[key], "diff": diff})
    differences = sum(1 for i in items if i["diff"])
    return {"items": items, "differences": differences, "reason": (reason or "").strip() or None,
            "entered": bool(entered)}


def _unclear_amount_header(headers: list, mapping: dict[str, int]) -> str | None:
    """The header of the column read as 고지액 when its name says 납입액 or 납부액."""
    for key in ("billed_amount", "legacy_paid", *(k for k in mapping if k.startswith("billed_amount"))):
        idx = mapping.get(key)
        if key == "legacy_paid" and "billed_amount" in mapping:
            continue  # both columns are in the file: 고지액 is the one read
        if idx is not None and idx < len(headers):
            header = str(headers[idx] or "").strip()
            if any(word in normalize_header(header) for word in AMOUNT_UNCLEAR):
                return header
    return None


def _wide_terms(options: dict, rules) -> dict:
    """The semesters of a From·To file without a semester column: the user's choice, else the two 산출 학기."""
    terms = rules.items("TUITION_SEMESTERS")
    out = {}
    for side, default in (("from", terms[0]), ("to", terms[-1])):
        given = options.get(f"term_{side}")
        out[side] = normalize_term(str(given)) if given else default
        if out[side] is None:
            raise UploadError(f"연도/학기 형식이 아닙니다: {given}")
    if out["from"] == out["to"]:
        raise UploadError("From 학기와 To 학기는 서로 달라야 합니다")
    return {**out, "choices": [{"value": t, "label": term_label(t)} for t in sorted({*terms, *out.values()})]}


async def analyze(session: AsyncSession, tenant: Tenant, form: OfficialForm, content: bytes, file_name: str, *,
                  mapping: dict | None = None, options: dict | None = None, aggregate: dict | None = None,
                  aggregate_reason: str | None = None) -> Analysis:
    spec = form.spec
    tables = read_tables(content, file_name)
    located = _locate(tables, spec)
    fingerprint = header_fingerprint(located.headers)
    profile_applied = False
    effective = dict(located.mapping)
    width = len(located.headers)
    if mapping is not None:
        override = mapping
        effective = _apply_mapping(effective, mapping, spec, width, strict=True)
    else:
        profile = await _profile(session, tenant, form, fingerprint)
        if profile is not None:
            effective = _apply_mapping(effective, profile.mapping, spec, width, strict=False)
            profile_applied = True
        override = profile.mapping if profile is not None else {}
    options = options or {}
    basis = options.get("amount_basis") or AMOUNT_BILLED
    if basis not in (AMOUNT_BILLED, AMOUNT_PAID):
        raise UploadError("등록금 열의 의미는 고지액(billed) 또는 납부액(paid)입니다")
    a = Analysis(form, located, effective, fingerprint, profile_applied, mapping is not None,
                 {"amount_basis": basis} if form.code == "6" else {})
    a.unmapped = [k for k, idx in override.items() if idx is None]
    if not override:  # a mapping made by hand says the file is of this form
        a.other_form = other_form(tables, spec)
    a.file_name = file_name[:FILE_NAME_MAX]
    a.file_sha256 = hashlib.sha256(content).hexdigest()
    if form.code == "6" and basis == AMOUNT_BILLED:
        header = _unclear_amount_header(located.headers, effective)
        if header is not None:  # confirmed by header, so another file or mapping asks again
            a.amount_check = {"header": header, "confirmed": options.get("amount_confirmed") == header}
    if lacks_terms(spec, effective):
        a.terms = _wide_terms(options, await load_ruleset(session, tenant))
        a.options |= {"term_from": a.terms["from"], "term_to": a.terms["to"]}
    terms = {PART_FROM: a.terms["from"], PART_TO: a.terms["to"]} if a.terms else None
    a.missing_columns = missing_required(spec, effective, terms)
    a.links = review(spec, located.headers, [r for _, r in data_rows(located.table, located.header_idx)], effective,
                     terms)
    if a.missing_columns:
        return a
    parsed = parse_table(located.table, located.header_idx, effective, spec, UPLOAD_ROW_LIMIT, located.sheet,
                         located.ignored, terms)
    a.rows = [RowCheck(p) for p in parsed.rows]
    if form.code == "6" and "refunded_or_leave" in effective and "refunded" not in effective:
        for r in a.rows:  # the old combined 휴학·자퇴·환불 column: N there means not refunded
            if r.values.get("refunded_or_leave") is False and r.values.get("refunded") is None:
                r.values["refunded"] = False
    for r in a.rows:
        r.parsed.errors.extend(_length_errors(form, tenant, r))
    await _enrich(session, tenant, a)
    for r in a.rows:
        r.result = _result(r)
    a.aggregate = _aggregate(a, aggregate, aggregate_reason)
    await _replace_notice(session, tenant, a)
    return a


def _display(key: str, value) -> str | None:
    if value is None:
        return None
    if key == "test":
        family, grade, score = value
        return " ".join(str(x) for x in (family, grade, score) if x is not None)
    if key in ("semester", "term", "admission_term"):
        return term_label(value)
    if isinstance(value, bool):
        return "Y" if value else "N"
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, int) and key.endswith(("amount", "_total")):
        return f"{value:,}"
    return str(value)


def _missing_message(r: RowCheck) -> list[str]:
    if not r.missing:
        return []
    labels = ", ".join(FIELD_LABELS.get(f, f) for f in r.missing)
    return [f"미입력: {labels} (확정 후 보완 입력하면 다시 계산됩니다)"]


def _shown_rows(a: Analysis) -> list[RowCheck]:
    """The first rows, and the error rows after them, so "오류 행 보기" finds them in a large file too (WO-H12)."""
    later = [r for r in a.rows[MAX_ROWS_RETURNED:] if r.parsed.errors]
    return a.rows[:MAX_ROWS_RETURNED] + later[:MAX_ROWS_RETURNED]


def analysis_body(a: Analysis) -> dict:
    """The 검증 response. Keeps the old wizard's keys (total, valid, error, preview, errors, mapping)."""
    spec = a.form.spec
    errors = [{"row": r.parsed.row_no, "field": r.parsed.part, "message": e}
              for r in a.rows for e in r.parsed.errors]
    if a.missing_columns:
        errors = [{"row": 0, "field": "", "message": m} for m in a.blockers]
    counts = {"total": len(a.rows), "valid": len(a.valid_rows), "error": len(a.error_rows),
              "warning": sum(1 for r in a.rows if r.result == "경고"),
              "excluded": sum(1 for r in a.rows if r.result == "집계 제외"),
              "missing": sum(1 for r in a.rows if r.result == "미입력")}
    return {
        "template": a.form.template_code, "form": a.form.code, "title": spec.title, **counts,
        "preview": a.preview or {"insert": 0, "update": 0, "delete": 0},
        "errors": errors[:MAX_ERRORS_RETURNED],
        "columns": [{"key": k, "header": spec.column(k).header} for k in a.form.display],
        "rows": [
            {"row": r.parsed.row_no, "label": r.parsed.label, "result": r.result,
             "cells": {k: _display(k, r.values.get(k)) for k in a.form.display},
             "messages": [*r.parsed.errors, *_missing_message(r), *r.reasons, *r.parsed.warnings]}
            for r in _shown_rows(a)
        ],
        "other_form": a.other_form, "first": a.first,
        "notices": a.notices, "aggregate": a.aggregate, "options": a.options,
        "amount_check": a.amount_check, "terms": a.terms,
        "replace": {k: v for k, v in a.replace.items() if k != "content_hash"} or None,
        "can_confirm": not a.blockers, "blockers": a.blockers, "mapping": _mapping_info(a),
    }


# ───────────── confirm ─────────────


def _from_core(mapping, value):
    return vocab.from_core(mapping, value) if value is not None else None


def _models(form: OfficialForm, tenant: Tenant, rows: list[RowCheck]) -> list[dict]:
    """Table rows (as insert values) for every valid row of the file."""
    t = {"tenant_id": tenant.id, "eval_year": tenant.eval_year}
    tc = {**t, "course_type": tenant.course_type}
    out: list[dict] = []
    for r in rows:
        v, n = r.values, r.parsed.row_no
        if form.code == "2":
            test = v.get("test")
            if test is not None and test[0] != TestFamily.NONE:
                family, grade, score = test
                out.append({"_model": LanguageScore, **tc, "row_no": n, "student_no": v["student_no"],
                            "test_family": str(family), "grade": grade or v.get("grade"),
                            "score": score if score is not None else v.get("score"), "test_date": v.get("test_date")})
            if v.get("claim_code") is not None:
                indicator = Indicator.LANG_NEW if v.get("scope") == "신입" else Indicator.LANG_ENROLLED
                out.append({"_model": ExemptionRecord, **tc, "indicator": str(indicator), "student_no": v["student_no"],
                            "code": v["claim_code"], "other_reason": v.get("other_reason"),
                            "evidence_ref": v.get("evidence_ref"), "source": CLAIM_SOURCE_UPLOAD})
        elif form.code == "4":
            gpa = v.get("gpa")
            letter = gpa if gpa in GRADE_LETTERS else None
            out.append({"_model": AttendanceRecord, **t, "row_no": n, "student_no": v["student_no"],
                        "attendance_rate": v["attendance_rate"],
                        "gpa": None if gpa is None or letter else Decimal(gpa), "gpa_letter": letter,
                        "semester": v.get("term")})
        elif form.code == "5":
            out.append({"_model": IllegalStayConfirmation, **t, "row_no": n, "student_no": v["student_no"],
                        "confirmed_date": v["confirmed_on"], "confirmed": True, "staff": v.get("staff")})
        elif form.code == "6":
            out.append({"_model": TuitionRecord, **t, "row_no": n, "student_no": v["student_no"],
                        "semester": v["semester"], "billed_amount": v.get("billed_amount"),
                        "tuition_paid": v.get("paid_amount") if v.get("paid_amount") is not None else v.get("legacy_paid"),
                        "paid_date": v.get("paid_date"), "payment_method": v.get("payment_method"),  # blank = 완납, but shown as 미확인
                        "refunded_or_leave": bool(v.get("refunded_or_leave")), "refunded": v.get("refunded"),
                        "returned_on": v.get("returned_on"), "scholarship": v.get("scholarship_amount") or 0,
                        "scholarship_type": v.get("scholarship_type"),
                        "scholarship_paid_date": v.get("scholarship_paid_date"),
                        "scholarship_confirmed": v.get("scholarship_confirmed"),
                        "scholarship_settled": v.get("scholarship_settled"), "note": v.get("note"),
                        **note_claim(Indicator.TUITION, v.get("note"))})
        elif form.code == "7":
            out.append({"_model": LawEducationCompletion, **t, "row_no": n, "student_no": v["student_no"],
                        "session_no": v["program_id"], "completed": bool(v["completed"]),
                        "education_date": v.get("edu_date"), "recognition_type": v.get("recognition_type"),
                        **note_claim(Indicator.LAW_EDU, v.get("note")), "note": v.get("note")})
        elif form.code == "8":
            out.append({"_model": ExemptionRecord, **tc, "indicator": str(Indicator.DROPOUT),
                        "student_no": v["student_no"], "code": v["claim_code"], "term": v.get("term"),
                        "other_reason": v.get("other_reason"), "evidence_ref": v.get("evidence_ref"),
                        "source": CLAIM_SOURCE_UPLOAD})
        elif form.code == "9":
            out.append({"_model": LawEducationSession, **t, "session_no": v["program_id"], "name": v["name"],
                        "education_date": v["edu_date"], "minutes": v["minutes"],
                        "mandatory_included": bool(v["topic_required_included"]), "topic": v.get("main_content"),
                        "instructor": v.get("instructor")})
    return out


_REPLACED = {"2": (LanguageScore,), "4": (AttendanceRecord,), "5": (IllegalStayConfirmation,), "6": (TuitionRecord,),
             "7": (LawEducationCompletion,), "8": (), "9": (LawEducationSession,)}


def _scope_where(model, tenant: Tenant) -> list:
    where = [model.tenant_id == tenant.id]
    if hasattr(model, "course_type"):
        where.append(model.course_type == tenant.course_type)
    if model is ExemptionRecord:
        where.append(ExemptionRecord.status != CLAIM_HIDDEN)  # kept by an undo until the student is back
    return where


async def _existing_count(session: AsyncSession, tenant: Tenant, code: str) -> int:
    total = 0
    for model in _REPLACED.get(code, ()):
        total += await session.scalar(select(func.count()).select_from(model).where(*_scope_where(model, tenant)))
    if code in CLAIM_INDICATORS:
        total += await session.scalar(select(func.count()).select_from(ExemptionRecord).where(
            *_scope_where(ExemptionRecord, tenant), ExemptionRecord.indicator.in_(CLAIM_INDICATORS[code])))
    return total


async def _claim_details(session: AsyncSession, tenant: Tenant) -> dict[tuple[str, str, int], dict]:
    """사전평가 점수 (WO-R4) and 어학연수 수료일 typed on the 소명 screen. Form (2) has no column for them, so a
    re-upload that keeps the student's 소명 code keeps them."""
    return {(r.indicator, r.student_no, r.code): {"pretest_score": r.pretest_score, "completed_on": r.completed_on}
            for r in (await session.scalars(
        select(ExemptionRecord).where(*_scope_where(ExemptionRecord, tenant),
                                      or_(ExemptionRecord.pretest_score.is_not(None),
                                          ExemptionRecord.completed_on.is_not(None))))).all()}


async def _insert(session: AsyncSession, values: list[dict]) -> None:
    by_model: dict = {}
    for v in values:
        by_model.setdefault(v.pop("_model"), []).append(v)
    for model, rows in by_model.items():
        for i in range(0, len(rows), INSERT_CHUNK):
            await session.execute(pg_insert(model).values(rows[i:i + INSERT_CHUNK]))


def _student_row(tenant: Tenant, v: dict, extra: list[str] | tuple[str, ...]) -> dict:
    row = {
        "tenant_id": tenant.id, "eval_year": tenant.eval_year, "course_type": tenant.course_type,
        "student_no": v["student_no"], "name": v["name"],
        "name_en": v.get("name_en"), "nationality": v.get("nationality"), "nationality_code": v.get("nationality_code"),
        "department": v.get("department"), "field_group": v.get("field_group"),
        "degree_program": _from_core(vocab.DEGREE_PROGRAM, v.get("program_level")),
        "admission_kind": _from_core(vocab.ADMISSION_KIND, v.get("admission_kind")),
        "entry_track": _from_core(vocab.ENTRY_TRACK, v.get("entry_track")),
        "admission_term": v.get("admission_term"), "admission_date": v.get("admission_date"),
        "academic_status": _from_core(vocab.ACADEMIC_STATUS, v.get("enrollment_status")),
        "status_changed_on": v.get("status_changed_on"), "english_country": bool(v.get("english_country")),
    }
    row.update({k: v.get(k) for k in extra})
    return row


def _too_long(model, values: dict) -> list[str]:
    """Text longer than its column would fail the whole confirm at the database; report it on the row."""
    out = []
    for name, value in values.items():
        column = model.__table__.c.get(name)
        length = getattr(column.type, "length", None) if column is not None else None
        if isinstance(value, str) and length and len(value) > length:
            out.append(f"값이 너무 깁니다 ({length}자까지): {value[:30]}")
    return out


def _length_errors(form: OfficialForm, tenant: Tenant, r: RowCheck) -> list[str]:
    if r.parsed.errors:
        return []
    if form.code == "1":
        return _too_long(Student, _student_row(tenant, r.values, CMS_STUDENT_KEYS))
    out = []
    for values in _models(form, tenant, [r]):
        out += _too_long(values.pop("_model"), values)
    return out


async def _apply_students(session: AsyncSession, tenant: Tenant, a: Analysis) -> dict:
    """Form (1) in place: upsert by 학번 (v2.3 columns always, CMS columns only when the file has them)."""
    mapped_extra = [k for k in CMS_STUDENT_KEYS if k in a.mapping]
    rows = [_student_row(tenant, r.values, mapped_extra) for r in a.valid_rows]
    in_file = {row["student_no"] for row in rows}
    deleted = (await session.execute(delete(Student).where(
        *_scope_where(Student, tenant), Student.student_no.not_in(in_file)))).rowcount if in_file else 0
    for i in range(0, len(rows), INSERT_CHUNK):
        chunk = rows[i:i + INSERT_CHUNK]
        stmt = pg_insert(Student).values(chunk)
        update_cols = [k for k in chunk[0] if k not in ("tenant_id", "eval_year", "student_no")]
        await session.execute(stmt.on_conflict_do_update(
            constraint="uq_students_tenant_no",
            set_={**{k: getattr(stmt.excluded, k) for k in update_cols}, "updated_at": func.now()}))
    return {"insert": a.preview.get("insert", 0), "update": a.preview.get("update", 0), "delete": deleted}


async def commit(session: AsyncSession, tenant: Tenant, a: Analysis, *, uploader: str, actor_user_id=None,
                 save_mapping: bool = False, mapping_name: str | None = None, acknowledged: bool = False) -> dict:
    if a.blockers:
        raise ConfirmBlocked(" / ".join(a.blockers))
    if a.replace.get("needs_ack") and not acknowledged:
        raise NeedsAcknowledgement("확인이 필요합니다: " + " / ".join(a.replace["warnings"]))
    code = a.form.code
    if save_mapping or a.explicit_mapping:  # X-01: a mapping fixed by hand is reused for this header shape
        await save_profile(session, tenant, a.form, a.fingerprint, {**dict.fromkeys(a.unmapped), **a.mapping},
                           mapping_name)

    keeper = undo.Keeper(session, tenant, code)  # WO-U5
    await keeper.before({r.values["student_no"] for r in a.valid_rows} if code == "1" else None)
    if code == "1":
        replaced = await _apply_students(session, tenant, a)
    else:
        deleted = 0
        for model in _REPLACED[code]:
            deleted += (await session.execute(delete(model).where(*_scope_where(model, tenant)))).rowcount
        details = await _claim_details(session, tenant) if code == "2" else {}
        if code in CLAIM_INDICATORS:
            deleted += (await session.execute(delete(ExemptionRecord).where(
                *_scope_where(ExemptionRecord, tenant),
                ExemptionRecord.indicator.in_(CLAIM_INDICATORS[code])))).rowcount
        values = _models(a.form, tenant, a.valid_rows)
        for v in values:  # one shape for every row of the insert
            if code == "2" and v["_model"] is ExemptionRecord:
                v.update(details.get((v["indicator"], v["student_no"], v["code"]),
                                     {"pretest_score": None, "completed_on": None}))
        inserted = len(values)
        await _insert(session, values)
        replaced = {"insert": inserted, "update": 0, "delete": deleted}

    revived = await keeper.after()
    now = now_utc()
    meta = {"form": code, "revived": revived, "file_rows": len(a.located.table) - a.located.header_idx - 1, "options": a.options,
            "content_hash": a.replace.get("content_hash"), "file_sha256": a.file_sha256,
            "file_name": a.file_name,
            "acknowledged": a.replace.get("warnings") or [], "amount_check": a.amount_check,
            "warning": sum(1 for r in a.rows if r.result == "경고"),
            "excluded": sum(1 for r in a.rows if r.result == "집계 제외"),
            "missing": sum(1 for r in a.rows if r.result == "미입력"), "replaced": replaced,
            "aggregate": a.aggregate, "wide": is_wide(a.form.spec, a.mapping)}
    batch = UploadBatch(tenant_id=tenant.id, template_code=a.form.template_code, uploader=uploader,
                        total_count=len(a.rows), success_count=len(a.valid_rows), error_count=len(a.error_rows),
                        uploaded_at=now, meta=meta)
    session.add(batch)
    await session.flush()
    await keeper.store(batch)
    session.add(AuditLog(tenant_id=tenant.id, actor_user_id=actor_user_id, action="UPLOAD_COMMIT",
                         target_type="upload_batches", target_id=str(batch.id),
                         meta={"template": a.form.template_code, "total": len(a.rows), **meta}))
    await session.flush()
    return {
        "batch_id": str(batch.id), "type": a.form.spec.title, "form": code, "uploader": uploader,
        "datetime": kst_text(now), "total": f"{len(a.rows)}행", "success": f"{len(a.valid_rows)}행",
        "error": f"{len(a.error_rows)}행", "replaced": replaced, "recalc": None,
        "ieqas": await recalculate_quietly(session, tenant.id),
    }


# ───────────── 오류 행 내려받기 ─────────────


def errors_workbook(a: Analysis) -> bytes:
    """The file's rows that have errors, cells as uploaded, with the messages in two extra columns."""
    wb = Workbook()
    ws = wb.active
    ws.title = "오류 행"
    headers = [("" if h is None else str(h)) for h in a.located.headers]
    ws.append(["행", *headers, "오류", "경고"])
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="FDECEA")
    by_row: dict[int, list[RowCheck]] = {}
    for r in a.error_rows:
        by_row.setdefault(r.parsed.row_no, []).append(r)
    table = a.located.table
    for row_no, checks in sorted(by_row.items()):
        cells = table[row_no - 1] if 0 < row_no <= len(table) else []
        errors = [f"{c.parsed.part + ': ' if c.parsed.part else ''}{e}" for c in checks for e in c.parsed.errors]
        warnings = [w for c in checks for w in c.parsed.warnings]
        ws.append([row_no, *[_plain(c) for c in cells], " / ".join(errors), " / ".join(warnings)])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _plain(value):
    if isinstance(value, (datetime, date, int, float, Decimal, str)) or value is None:
        return value
    return str(value)
