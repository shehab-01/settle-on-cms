"""Screen inputs of IEQAS v2.3: 내국인 집계, 공시값 (form 10) and 공시 대조, 학과 → 계열 map.

Ported from settleon-NRF (app/disclosure/service.py, app/api/inputs_routes.py) onto the CMS's async session.

공시 대조 (WO-09): import 대학알리미 files, sum the school's rows, compare with SettleOn's 소명 전 values.
4년제 schools import the 대학 file (학부 → 학위과정 column) and the 대학원 file (→ 학위과정(대학원) column);
전문대학 the 전문대 file; 대학원대학 the 대학원대학 file, which goes to the 학위과정 column (서식 B10).
For each (file kind, level) the latest import counts. 엑셀 업로드 lists the files as form (10) (WO-R9): ``preview``
says what a file would replace, and an import that replaces typed-in values or repeats the applied file needs the
user's 확인, as the other forms do (WO-U1, U2).
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.services import ieqas_vocab as vocab
from api.services.ieqas_recalc import context_for, load_data, load_ruleset
from ieqas.calc.dropout import roster_recount
from ieqas.calc.formulas import lang_ratio
from ieqas.calc.language import compute_lang_enrolled
from ieqas.core.decimal_utils import format_decimal
from ieqas.core.terms import normalize_term, term_label
from ieqas.disclosure.parser import (
    KIND_LANG,
    LEVEL_COLLEGE,
    LEVEL_GRAD,
    LEVEL_GRAD_UNIV,
    LEVEL_LABELS,
    LEVEL_UNIV,
    normalize_school_name,
    parse_disclosure,
)
from api.timefmt import kst_text
from ieqas.domain import Indicator
from ieqas.uploads.reader import UploadError
from models import (
    DeptFieldMap,
    DisclosureEvidenceFile,
    DisclosureImport,
    DisclosureValue,
    DomesticTuitionInput,
    SchoolNameMap,
    Student,
    Tenant,
)

# core school type → {level: column} for 4-바-1 (dropout sums every level)
LEVEL_COLUMNS = {
    "univ4": {LEVEL_UNIV: "degree", LEVEL_GRAD: "grad"},
    "college": {LEVEL_COLLEGE: "degree"},
    "grad_univ": {LEVEL_GRAD_UNIV: "degree"},
}
LANG_FIELDS = ("enrolled", "topik", "english_track", "english_country")
DOMESTIC_FIELDS = ("student_count", "tuition_total", "scholarship_total")
LANG_VALUE_FIELDS = tuple(f"{f}_{c}" for f in LANG_FIELDS for c in ("degree", "grad"))
DROPOUT_VALUE_FIELDS = ("enrolled", "dropped", "claimed_enrolled", "claimed_dropped")
DISCLOSURE_FIELDS = {str(Indicator.LANG_ENROLLED): LANG_VALUE_FIELDS, str(Indicator.DROPOUT): DROPOUT_VALUE_FIELDS}
DISCLOSURE_INDICATORS = tuple(DISCLOSURE_FIELDS)


KIND_TITLES = {"4-1": "4-바-1 언어능력", "4-2": "4-바-2 중도탈락"}


class NeedsAcknowledgement(ValueError):
    """The file would replace typed-in 공시값 or repeats the applied file, and the 확인 was not given."""


class InputError(ValueError):
    """A value the screen sent cannot be stored (shown to the user as is)."""


def _scope(model, tenant: Tenant) -> list:
    return [model.tenant_id == tenant.id, model.course_type == tenant.course_type]


def _school_type(tenant: Tenant) -> str:
    return str(vocab.to_core(vocab.SCHOOL_TYPE, tenant.school_type))


# ───────────── 내국인 집계 ─────────────


async def get_domestic(session: AsyncSession, tenant: Tenant) -> dict:
    semesters = (await load_ruleset(session, tenant)).items("TUITION_SEMESTERS")
    stored = {d.semester: d for d in (await session.scalars(
        select(DomesticTuitionInput).where(*_scope(DomesticTuitionInput, tenant)))).all()}
    rows = [{"semester": sem, "label": term_label(sem),
             **{f: getattr(stored[sem], f) if sem in stored else None for f in DOMESTIC_FIELDS}}
            for sem in semesters]
    return {"rows": rows, "unit": "원",
            "note": "학부(평가 대상 범위) 내국인 값을 학기별 원 단위로 입력합니다. 합계는 천원 미만을 버립니다."}


async def put_domestic(session: AsyncSession, tenant: Tenant, rows: list[dict]) -> tuple[dict, dict]:
    """Replace 내국인 집계. Returns (before, after) by semester for the audit log."""
    semesters = (await load_ruleset(session, tenant)).items("TUITION_SEMESTERS")
    after: dict[str, dict] = {}
    for row in rows:
        sem = normalize_term(row["semester"])
        if sem not in semesters:
            raise InputError(f"산출 대상 학기가 아닙니다: {row['semester']}")
        if sem in after:
            raise InputError(f"학기가 두 번 있습니다: {term_label(sem)}")
        after[sem] = {f: row[f] for f in DOMESTIC_FIELDS}
    existing = (await session.scalars(select(DomesticTuitionInput).where(*_scope(DomesticTuitionInput, tenant)))).all()
    before = {d.semester: {f: getattr(d, f) for f in DOMESTIC_FIELDS} for d in existing}
    await session.execute(delete(DomesticTuitionInput).where(*_scope(DomesticTuitionInput, tenant)))
    session.add_all(DomesticTuitionInput(tenant_id=tenant.id, course_type=tenant.course_type, semester=sem, **values)
                    for sem, values in after.items())
    await session.flush()
    return before, after


# ───────────── 학과 → 계열 ─────────────


async def get_dept_map(session: AsyncSession, tenant: Tenant) -> dict:
    mapping = dict((await session.execute(select(DeptFieldMap.department, DeptFieldMap.field_group)
                                          .where(*_scope(DeptFieldMap, tenant)))).all())
    # only the departments the map is still needed for: some student there has no 계열 in form (1)
    departments = sorted({d for d in await session.scalars(
        select(Student.department).where(*_scope(Student, tenant),
                                         func.coalesce(func.trim(Student.field_group), "") == "")) if d})
    return {"rows": [{"department": k, "field_group": v} for k, v in sorted(mapping.items())],
            "unmapped": [d for d in departments if d not in mapping]}


async def put_dept_map(session: AsyncSession, tenant: Tenant, rows: list[dict]) -> tuple[dict, dict]:
    """Replace the map. An empty 계열 in form (1) is filled from it when calculating; students are not changed."""
    before = dict((await session.execute(select(DeptFieldMap.department, DeptFieldMap.field_group)
                                         .where(*_scope(DeptFieldMap, tenant)))).all())
    after = {}
    for row in rows:
        department, field_group = row["department"].strip(), row["field_group"].strip()
        if not department or not field_group:
            raise InputError("학과와 계열을 모두 입력하세요")
        after[department] = field_group
    await session.execute(delete(DeptFieldMap).where(*_scope(DeptFieldMap, tenant)))
    session.add_all(DeptFieldMap(tenant_id=tenant.id, course_type=tenant.course_type, department=k, field_group=v)
                    for k, v in after.items())
    await session.flush()
    return before, after


# ───────────── 공시값 (양식 10) ─────────────


def _value_body(row: DisclosureValue) -> dict:
    return {"title_year": row.title_year, "base_year": row.base_year,
            **{f: getattr(row, f) for f in DISCLOSURE_FIELDS[row.indicator]},
            "mismatch_reason": row.mismatch_reason, "source": row.source, "source_file": row.source_file}


async def _latest_value(session: AsyncSession, tenant: Tenant, indicator: str) -> DisclosureValue | None:
    return await session.scalar(select(DisclosureValue).where(
        *_scope(DisclosureValue, tenant), DisclosureValue.indicator == indicator,
    ).order_by(DisclosureValue.base_year.desc()).limit(1))


async def get_disclosures(session: AsyncSession, tenant: Tenant) -> dict:
    out = {}
    for indicator in DISCLOSURE_FIELDS:
        row = await _latest_value(session, tenant, indicator)
        out[indicator] = None if row is None else _value_body(row)
    return out


async def put_disclosure(session: AsyncSession, tenant: Tenant, indicator: str, data: dict) -> tuple[dict | None, dict]:
    """Typed-in 공시값 (source manual). Returns (before, after) for the audit log.

    A school type without the 일반 대학원 column (전문대학, 대학원대학: TC-13) cannot enter it.
    """
    fields = DISCLOSURE_FIELDS[indicator]
    if indicator == str(Indicator.LANG_ENROLLED):
        unused = [f for f in fields if f.endswith("_grad") and data.get(f) is not None
                  and "grad" not in _lang_columns(tenant)]
        if unused:
            raise InputError("이 학교 유형에는 공시 '학위과정(대학원)' 컬럼이 없습니다. 학위과정 컬럼에 입력하세요: "
                             + ", ".join(unused))
    row = await session.scalar(select(DisclosureValue).where(
        *_scope(DisclosureValue, tenant), DisclosureValue.indicator == indicator,
        DisclosureValue.base_year == data["base_year"]))
    keys = ("title_year", *fields, "mismatch_reason")
    before = None if row is None else {k: getattr(row, k) for k in keys}
    if row is None:
        row = DisclosureValue(tenant_id=tenant.id, course_type=tenant.course_type, indicator=indicator,
                              base_year=data["base_year"], title_year=data["title_year"])
        session.add(row)
    for k in keys:
        setattr(row, k, data.get(k))
    row.source, row.source_file = "manual", None
    await session.flush()
    return before, {k: data.get(k) for k in keys}


def _dotted(d) -> str:
    return f"{d.year}.{d.month}.{d.day}"


def _compare_year(rules, indicator: str) -> int | None:
    """The base year 공시 대조 compares for ``indicator`` (from the rules), or None."""
    if indicator == Indicator.LANG_ENROLLED:
        return rules.date("LANG_ENR_BASIS_DATE").year if rules.has("LANG_ENR_BASIS_DATE") else None
    if rules.has("DROPOUT_PERIOD", param="basis_date"):
        return rules.date("DROPOUT_PERIOD", param="basis_date").year
    return None


async def disclosure_years(session: AsyncSession, tenant: Tenant, indicator: str) -> dict[str, int]:
    """The years a typed 공시값 is for when the screen does not name them."""
    base = _compare_year(await load_ruleset(session, tenant), indicator)
    return {"title_year": tenant.eval_year, "base_year": base or tenant.eval_year}


async def set_reason(session: AsyncSession, tenant: Tenant, indicator: str, reason: str | None) -> tuple:
    """The 불일치 사유 goes on the 공시 row 공시 대조 shows (its base year), else on the latest one."""
    year = _compare_year(await load_ruleset(session, tenant), indicator)
    row = None if year is None else await session.scalar(select(DisclosureValue).where(
        *_scope(DisclosureValue, tenant), DisclosureValue.indicator == indicator, DisclosureValue.base_year == year))
    row = row or await _latest_value(session, tenant, indicator)
    if row is None:
        raise LookupError("공시값이 없습니다")
    before, row.mismatch_reason = row.mismatch_reason, (reason or "").strip() or None
    await session.flush()
    return before, row.mismatch_reason


# ───────────── 학교명 매핑 (shared by every school) ─────────────


async def _aliases(session: AsyncSession) -> dict[str, str]:
    return {normalize_school_name(m.alias): normalize_school_name(m.canonical)
            for m in (await session.scalars(select(SchoolNameMap))).all()}


async def get_school_names(session: AsyncSession, tenant: Tenant) -> dict:
    own = normalize_school_name(tenant.name)
    rows = (await session.scalars(select(SchoolNameMap).order_by(SchoolNameMap.alias))).all()
    return {"school": tenant.name,
            "aliases": [{"alias": m.alias, "note": m.note} for m in rows if normalize_school_name(m.canonical) == own]}


async def put_school_names(session: AsyncSession, tenant: Tenant, rows: list[dict]) -> None:
    """The list is shared, so a school manages only the names that point to its own name."""
    own = normalize_school_name(tenant.name)
    existing = (await session.scalars(select(SchoolNameMap))).all()
    taken = {normalize_school_name(m.alias): m for m in existing if normalize_school_name(m.canonical) != own}
    for m in existing:
        if normalize_school_name(m.canonical) == own:
            await session.delete(m)
    await session.flush()
    seen = set()
    for row in rows:
        alias = (row.get("alias") or "").strip()
        key = normalize_school_name(alias)
        if not alias or key == own or key in seen:
            continue
        if key in taken:
            raise InputError(f"'{alias}'은(는) 다른 학교의 별칭으로 등록되어 있습니다")
        seen.add(key)
        session.add(SchoolNameMap(alias=alias, canonical=tenant.name, note=row.get("note")))
    await session.flush()


# ───────────── 공시 파일 가져오기 · 대조 (WO-09) ─────────────


@dataclass
class DisclosureFile:
    """A read 공시 file: what it is and this school's rows in it."""

    kind: str
    school_level: str
    title_year: int
    base_year: int
    totals: dict
    matched_rows: list[dict]


async def read_disclosure(session: AsyncSession, tenant: Tenant, file_name: str, content: bytes, *,
                          school_level: str | None = None, title_year: int | None = None,
                          school_name: str | None = None) -> DisclosureFile:
    parsed = parse_disclosure(content, file_name, school_level=school_level, title_year=title_year)
    allowed = LEVEL_COLUMNS[_school_type(tenant)]
    if parsed.school_level not in allowed:
        raise UploadError(f"{LEVEL_LABELS[parsed.school_level]} 파일은 이 학교 유형에 쓰지 않습니다 "
                          f"({', '.join(LEVEL_LABELS[x] for x in allowed)} 파일을 올려 주세요)")
    aliases = await _aliases(session)

    def key(name: str) -> str:
        n = normalize_school_name(name)
        return aliases.get(n, n)

    target = key(school_name or tenant.name)
    matched = [r for r in parsed.rows if key(r["school"]) == target]
    if not matched:
        near = sorted({r["school"] for r in parsed.rows if target[:2] and target[:2] in r["normalized"]})[:5]
        hint = f" 비슷한 이름: {', '.join(near)}" if near else ""
        raise UploadError(f"파일에 '{school_name or tenant.name}' 행이 없습니다. 공시 대조 화면 아래 '보조'의 학교명 별칭을 확인하세요.{hint}")
    fields = [f for f in matched[0] if f not in ("school", "normalized", "rate")]
    return DisclosureFile(parsed.kind, parsed.school_level, parsed.title_year, parsed.base_year,
                          {f: sum(r[f] or 0 for r in matched) for f in fields},
                          [{k: v for k, v in r.items() if k != "normalized"} for r in matched])


async def _value_for(session: AsyncSession, tenant: Tenant, kind: str, base_year: int) -> DisclosureValue | None:
    indicator = str(Indicator.LANG_ENROLLED if kind == KIND_LANG else Indicator.DROPOUT)
    return await session.scalar(select(DisclosureValue).where(
        *_scope(DisclosureValue, tenant), DisclosureValue.indicator == indicator,
        DisclosureValue.base_year == base_year))


async def _replaces(session: AsyncSession, tenant: Tenant, f: DisclosureFile) -> tuple[DisclosureImport | None, list[str]]:
    """(the import this file replaces, the warnings that need the 확인)."""
    value = await _value_for(session, tenant, f.kind, f.base_year)
    if value is None:
        return None, []
    if value.source != "import":
        return None, [f"직접 입력한 공시값({KIND_TITLES[f.kind]}, 기준연도 {f.base_year})이 이 파일의 값으로 바뀝니다"]
    current = await session.scalar(select(DisclosureImport).where(
        *_scope(DisclosureImport, tenant), DisclosureImport.file_kind == f.kind,
        DisclosureImport.base_year == f.base_year, DisclosureImport.school_level == f.school_level,
    ).order_by(DisclosureImport.created_at.desc()).limit(1))
    if current is not None and (current.totals, current.matched_rows) == (f.totals, f.matched_rows):
        return current, [f"이미 반영된 파일과 같습니다 ({current.file_name}, {kst_text(current.created_at)} 한국 시간)"]
    return current, []


async def preview_disclosure(session: AsyncSession, tenant: Tenant, file_name: str, content: bytes, **options) -> dict:
    """파일 검증 of a 공시 file: what it holds for this school and what 확정 would replace. Nothing is stored."""
    f = await read_disclosure(session, tenant, file_name, content, **options)
    current, warnings = await _replaces(session, tenant, f)
    indicator = str(Indicator.LANG_ENROLLED if f.kind == KIND_LANG else Indicator.DROPOUT)
    year = _compare_year(await load_ruleset(session, tenant), indicator)
    notices = [] if year in (None, f.base_year) else [
        f"이 파일의 기준연도는 {f.base_year}입니다. 공시 대조는 {year}년 값을 쓰므로 대조 결과는 바뀌지 않습니다"]
    return {"file_name": file_name, "file_kind": f.kind, "school_level": f.school_level, "title_year": f.title_year,
            "base_year": f.base_year, "totals": f.totals, "matched_rows": f.matched_rows,
            "current": None if current is None else {"file_name": current.file_name, "totals": current.totals,
                                                     "datetime": kst_text(current.created_at)},
            "warnings": warnings, "notices": notices}


async def import_disclosure(session: AsyncSession, tenant: Tenant, file_name: str, content: bytes, *,
                            acknowledged: bool = False, uploader: str = "", **options) -> DisclosureImport:
    f = await read_disclosure(session, tenant, file_name, content, **options)
    _, warnings = await _replaces(session, tenant, f)
    if warnings and not acknowledged:
        raise NeedsAcknowledgement("확인이 필요합니다: " + " / ".join(warnings))
    record = DisclosureImport(tenant_id=tenant.id, course_type=tenant.course_type, file_name=file_name[:300],
                              file_kind=f.kind, school_level=f.school_level, title_year=f.title_year,
                              base_year=f.base_year, totals=f.totals, matched_rows=f.matched_rows,
                              uploader=uploader[:100])
    session.add(record)
    await session.flush()
    await rebuild_value(session, tenant, record)
    return record


async def rebuild_value(session: AsyncSession, tenant: Tenant, newest: DisclosureImport) -> DisclosureValue:
    """The 공시값 of one (file kind, base year) from the latest import of each level."""
    kind, base_year = newest.file_kind, newest.base_year
    imports = (await session.scalars(select(DisclosureImport).where(
        *_scope(DisclosureImport, tenant), DisclosureImport.file_kind == kind, DisclosureImport.base_year == base_year,
    ).order_by(DisclosureImport.created_at))).all()
    latest = {imp.school_level: imp for imp in imports}
    latest[newest.school_level] = newest  # same-transaction imports share created_at
    indicator = str(Indicator.LANG_ENROLLED if kind == KIND_LANG else Indicator.DROPOUT)
    value = await _value_for(session, tenant, kind, base_year)
    if value is None:
        value = DisclosureValue(tenant_id=tenant.id, course_type=tenant.course_type, indicator=indicator,
                                base_year=base_year, title_year=newest.title_year)
        session.add(value)
    if kind == KIND_LANG:
        columns = LEVEL_COLUMNS[_school_type(tenant)]
        for f in LANG_VALUE_FIELDS:
            setattr(value, f, None)
        for level, imp in latest.items():
            col = columns.get(level)
            if col is None:
                continue
            for f in LANG_FIELDS:
                setattr(value, f"{f}_{col}", (getattr(value, f"{f}_{col}") or 0) + imp.totals.get(f, 0))
    else:
        value.enrolled = sum(imp.totals.get("enrolled", 0) for imp in latest.values())
        value.dropped = sum(imp.totals.get("dropped", 0) for imp in latest.values())
    value.title_year = max(imp.title_year for imp in latest.values())
    value.source = "import"
    value.source_file = ", ".join(imp.file_name for imp in latest.values())[:300]
    await session.flush()
    return value


def import_body(r: DisclosureImport) -> dict:
    return {"id": str(r.id), "file_name": r.file_name, "file_kind": r.file_kind, "school_level": r.school_level,
            "title_year": r.title_year, "base_year": r.base_year, "totals": r.totals, "matched_rows": r.matched_rows,
            "created_at": r.created_at, "datetime": kst_text(r.created_at)}


async def imports_with_status(session: AsyncSession, tenant: Tenant) -> list[tuple[DisclosureImport, bool]]:
    """Newest first, each with whether its numbers are the 공시값 in use (WO-U4)."""
    rows = (await session.scalars(select(DisclosureImport).where(*_scope(DisclosureImport, tenant))
                                  .order_by(DisclosureImport.created_at.desc()))).all()
    imported = {(v.indicator, v.base_year) for v in (await session.scalars(select(DisclosureValue).where(
        *_scope(DisclosureValue, tenant), DisclosureValue.source == "import"))).all()}
    seen: set[tuple] = set()
    out = []
    for r in rows:
        key = (r.file_kind, r.base_year, r.school_level)
        indicator = str(Indicator.LANG_ENROLLED if r.file_kind == KIND_LANG else Indicator.DROPOUT)
        out.append((r, key not in seen and (indicator, r.base_year) in imported))
        seen.add(key)
    return out


async def list_imports(session: AsyncSession, tenant: Tenant) -> list[dict]:
    return [{**import_body(r), "in_use": used} for r, used in await imports_with_status(session, tenant)]


def import_label(r: DisclosureImport) -> str:
    return f"대학알리미 공시값 ({KIND_TITLES[r.file_kind].split()[0]} · {LEVEL_LABELS[r.school_level]})"


def _lang_columns(tenant: Tenant) -> set[str]:
    """The 4-바-1 columns the school type has: 학위과정 always, 학위과정(대학원) for 4년제 only."""
    return set(LEVEL_COLUMNS[_school_type(tenant)].values())


def _item(field: str, label: str, ours, theirs) -> dict:
    diff = None if ours is None or theirs is None else ours - theirs
    return {"field": field, "label": label, "settleon": ours, "disclosure": theirs, "diff": diff, "match": diff == 0}


async def compare(session: AsyncSession, tenant: Tenant) -> dict:
    """4-바-1 vs 재학 소명 전 (form cells n1..n6, d1/d2) and 4-바-2 vs the roster recount (WO §4 산출 check),
    each with the files attached to its 불일치 소명 (``evidence``).
    """
    out = await _compare_values(session, tenant)
    files = (await session.scalars(select(DisclosureEvidenceFile).where(*_scope(DisclosureEvidenceFile, tenant))
                                   .order_by(DisclosureEvidenceFile.created_at, DisclosureEvidenceFile.id))).all()
    for key, entry in out.items():
        if "base_year" in entry:
            entry["evidence"] = [
                {"id": str(f.id), "file_name": f.file_name, "size_bytes": f.size_bytes,
                 "content_type": f.content_type, "created_at": f.created_at.isoformat() if f.created_at else None}
                for f in files if f.indicator == key and f.base_year == entry["base_year"]
            ]
    return out


async def _compare_values(session: AsyncSession, tenant: Tenant) -> dict:
    rules = await load_ruleset(session, tenant)
    ctx = context_for(tenant, rules)
    data = await load_data(session, tenant, rules)
    out: dict = {}

    lang_key = str(Indicator.LANG_ENROLLED)
    lang_year = _compare_year(rules, lang_key)
    lang = None if lang_year is None else await session.scalar(select(DisclosureValue).where(
        *_scope(DisclosureValue, tenant), DisclosureValue.indicator == lang_key, DisclosureValue.base_year == lang_year))
    if lang_year is None:
        out[lang_key] = {"status": "not_applicable", "items": []}
    elif lang is None:
        out[lang_key] = {"status": "missing", "base_year": lang_year, "items": []}
    else:
        before = compute_lang_enrolled(data.students, data.scores, data.claims_enrolled, ctx).before
        labels = {"topik": "TOPIK", "english_track": "영어트랙", "english_country": "영어권", "enrolled": "유학생 수"}
        cells = {"topik": ("n1", "n2"), "english_track": ("n3", "n4"), "english_country": ("n5", "n6"),
                 "enrolled": ("d1", "d2")}
        items = [
            _item(f"{f}_{col}", f"{labels[f]} · {col_label}", before.cells.get(cell), getattr(lang, f"{f}_{col}"))
            for f in LANG_FIELDS
            for col, cell, col_label in zip(("degree", "grad"), cells[f], ("학위과정", "학위과정(대학원)"), strict=True)
            if col in _lang_columns(tenant)
        ]
        nums = [getattr(lang, f"{f}_{c}") or 0 for f in ("topik", "english_track", "english_country")
                for c in ("degree", "grad")]
        theirs = lang_ratio(nums, [lang.enrolled_degree or 0, lang.enrolled_grad or 0])
        out[lang_key] = {
            "status": "match" if all(i["match"] for i in items) else "mismatch", "base_year": lang_year,
            "items": items, "settleon_ratio": format_decimal(before.ratio) if before.ratio is not None else None,
            "disclosure_ratio": format_decimal(theirs) if theirs is not None else None,
            "reason": lang.mismatch_reason, "source": lang.source, "source_file": lang.source_file,
        }

    drop_key = str(Indicator.DROPOUT)
    if not rules.has("DROPOUT") or not rules.has("DROPOUT_PERIOD", param="basis_date"):
        out[drop_key] = {"status": "not_applicable", "items": []}
        return out
    drop_year = _compare_year(rules, drop_key)
    drop = await session.scalar(select(DisclosureValue).where(
        *_scope(DisclosureValue, tenant), DisclosureValue.indicator == drop_key, DisclosureValue.base_year == drop_year))
    if drop is None:
        out[drop_key] = {"status": "missing", "base_year": drop_year, "items": []}
    else:
        recount = roster_recount(data.students, ctx)
        on, start, end = (_dotted(rules.date("DROPOUT_PERIOD", param=p))
                          for p in ("basis_date", "window_start", "window_end"))
        items = [_item("enrolled", f"재적 ({on})", recount["enrolled"], drop.enrolled),
                 _item("dropped", f"중도탈락 ({start}~{end})", recount["dropped"], drop.dropped)]
        out[drop_key] = {"status": "match" if all(i["match"] for i in items) else "mismatch", "base_year": drop_year,
                         "items": items, "reason": drop.mismatch_reason, "source": drop.source,
                         "source_file": drop.source_file}
    return out
