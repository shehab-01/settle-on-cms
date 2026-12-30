"""정성 실적 자료 (WO-33): the texts, files and pictures of the six 정성 지표, for the 평가연도 being worked on.

One store for every track. The text is saved by the screen while it is typed, so every save names the ``version`` it
started from: two people on the same 지표 cannot overwrite each other unnoticed. A changed text loses its 완료.

A school of the 신규 track also types the numbers of 별첨1 here (``form``, ``ieqas/qualitative/tables.py``; WO-33, 2-1). The
30% 규정 among them is stored once, with the settings of the year (``tenants.video30_rule_*``), as 종합 판정 shows it.

데이터 초기화 leaves all of it (it is written by hand, not uploaded); a 마감 copies it, and 초안 삭제 backs it up first.
"""

from __future__ import annotations

import hashlib
import tempfile
import uuid
import zipfile
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from typing import IO

from sqlalchemy import delete, func, literal, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer
from starlette.concurrency import run_in_threadpool

from api.services import years
from api.services.ieqas_claims import EVIDENCE_EXTENSIONS, ClaimError, checked_file
from api.services.ieqas_vocab import SCHOOL_TYPE
from ieqas.domain import SchoolType
from ieqas.qualitative import CODES, SETTLED, Proof, State, bundle, indicators, state_of
from ieqas.qualitative import doc as docs
from ieqas.qualitative import images as pictures
from ieqas.qualitative import tables
from ieqas.qualitative.printed import Picture, Written
from ieqas.reports.content import ReportData, file_name
from models import QualitativeFile, QualitativeImage, QualitativeText, Tenant, User

MB = 1024 * 1024
IMAGE_BYTES = 5 * MB
IMAGES = 20  # in one text
FILES = 50  # of one 지표
REASON_LIMIT = 2000
MAX_PAGE = 9999
EXTENSIONS = (*EVIDENCE_EXTENSIONS, "ppt", "pptx")
REPORT_IMAGE_BYTES = 150 * MB  # the report is made in memory
COMPRESSED = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".zip", ".docx", ".xlsx", ".pptx", ".hwpx")
KEEP_UNUSED = timedelta(days=1)  # a picture taken out of a text can come back with 실행 취소


class QualitativeError(ValueError):
    """The message is for the user."""


class Conflict(QualitativeError):
    """Somebody else saved the text in the meantime."""


class NotFound(LookupError):
    pass


def listed(tenant: Tenant) -> list[dict]:
    return indicators(SCHOOL_TYPE.get(tenant.school_type, SchoolType.UNIV4), tenant.eval_year)


def _known(code: str) -> str:
    if code not in CODES:
        raise NotFound("정성 지표가 아닙니다")
    return code


async def _texts(session: AsyncSession, tenant: Tenant) -> dict[str, QualitativeText]:
    return {t.code: t for t in await session.scalars(select(QualitativeText).where(QualitativeText.tenant_id == tenant.id))}


async def _files(session: AsyncSession, tenant: Tenant, code: str | None = None) -> list[QualitativeFile]:
    of_code = [QualitativeFile.code == code] if code else []
    return list(await session.scalars(
        select(QualitativeFile).where(QualitativeFile.tenant_id == tenant.id, *of_code)
        .order_by(QualitativeFile.created_at, QualitativeFile.id)))


def rule_of(tenant: Tenant) -> tables.Rule:
    return tables.Rule(tenant.video30_rule_exists, tenant.video30_rule_text or "")


def asks_tables(tenant: Tenant, code: str) -> bool:
    """The 지표 has 별첨1 표 입력: of the 신규인증 only."""
    return tenant.track == "new" and code in tables.CODES


def _missing(tenant: Tenant, text: QualitativeText) -> int:
    return tables.missing(text.code, text.form, rule_of(tenant)) if asks_tables(tenant, text.code) else 0


def _state(tenant: Tenant, text: QualitativeText | None, files: int) -> State:
    if text is None:
        return state_of(not_applicable=False, reason="", done=False, has_content=False, files=files)
    written = docs.has_content(text.doc) or (asks_tables(tenant, text.code) and tables.has_content(text.code, text.form))
    return state_of(not_applicable=text.not_applicable, reason=text.na_reason, done=text.done_at is not None,
                    has_content=written, files=files, missing=_missing(tenant, text))


def _proofs(files: Iterable[QualitativeFile]) -> list[Proof]:
    return [Proof(str(f.id), f.code, f.file_name, f.report_page) for f in files]


def zip_name(session: AsyncSession, tenant: Tenant) -> str:
    return file_name(ReportData(track="new", year=tenant.eval_year, school=tenant.name, campus=tenant.campus,
                                rules=None, outcomes={}, draft=years.on_draft(session)), "proof_zip")


async def overview(session: AsyncSession, tenant: Tenant) -> dict:
    """The six with their state, and the 별첨2 as its zip will be."""
    texts, files = await _texts(session, tenant), await _files(session, tenant)
    out = []
    for i in listed(tenant):
        text, own = texts.get(i["code"]), sum(1 for f in files if f.code == i["code"])
        out.append({**{k: i[k] for k in ("code", "no", "sub", "name")}, "state": _state(tenant, text, own),
                    "needs_reason": bool(text and text.not_applicable and not text.na_reason.strip())})
    proofs = _proofs(f for f in files if f.is_proof)
    return {
        "year": tenant.eval_year, "school": tenant.name, "indicators": out,
        "settled": sum(1 for i in out if i["state"] in SETTLED), "total": len(out),
        "proofs": {
            "zip": zip_name(session, tenant),
            "count": len(proofs), "missing_pages": [p.file_name for p in proofs if p.page is None],
            "folders": [{"name": f.name, "files": [{"name": name, "page": p.page} for name, p in f.files]}
                        for f in bundle(listed(tenant), proofs, tenant.name)],
        },
    }


def _settled(tenant: Tenant, texts: dict[str, QualitativeText]) -> int:
    return sum(_state(tenant, texts.get(code), 0) in SETTLED for code in CODES)


async def settled_by_year(session: AsyncSession, tenant_id: uuid.UUID) -> dict[int, int]:
    """평가연도 → how many of the 지표 are 완료 or 해당없음. A change takes ``done_at`` back; only the numbers of 별첨1 can be
    missing in spite of it, when the 신청 트랙 or the 30% 규정 was changed later."""
    t, settings, out = QualitativeText, await years.settings_by_year(session, tenant_id), {}
    for year, code, na, form in await session.execute(
            select(t.eval_year, t.code, t.not_applicable, t.form).where(
                t.tenant_id == tenant_id, t.code.in_(CODES), t.done_at.is_not(None)).execution_options(all_years=True)):
        of = settings.get(year, {})
        rule = tables.Rule(of.get("video30_rule_exists"), of.get("video30_rule_text") or "")
        if na or of.get("track") != "new" or not tables.missing(code, form, rule):
            out[year] = out.get(year, 0) + 1
    return out


async def unfinished(session: AsyncSession, tenant: Tenant) -> int:
    """How many of the 지표 are neither 완료 nor 해당없음."""
    return len(CODES) - _settled(tenant, await _texts(session, tenant))


async def typed_tables(session: AsyncSession, tenant: Tenant) -> tuple[dict[str, tuple[dict, tables.Rule]], dict[str, int]]:
    """별첨1 표 입력 for the workbook: what was typed by 지표, and how many places of it are empty. A 해당없음 leaves its sheet
    blank and misses nothing."""
    texts, rule = await _texts(session, tenant), rule_of(tenant)
    asked = [c for c in tables.CODES if not (c in texts and texts[c].not_applicable)]
    forms = {c: texts[c].form if c in texts else {} for c in asked}
    return ({c: (form, rule) for c, form in forms.items()},
            {c: n for c, form in forms.items() if (n := tables.missing(c, form, rule))})


async def for_report(session: AsyncSession, tenant: Tenant) -> dict:
    """What the 신규인증 report prints of them: arguments of ``ReportData``."""
    texts = await _texts(session, tenant)
    ids = {uuid.UUID(i) for t in texts.values() if not t.not_applicable for i in docs.image_ids(t.doc)}
    own = [QualitativeImage.tenant_id == tenant.id, QualitativeImage.id.in_(ids)]
    if (await session.scalar(select(func.sum(QualitativeImage.size_bytes)).where(*own)) or 0) > REPORT_IMAGE_BYTES:
        raise QualitativeError(f"보고서 한 개에 넣을 수 있는 그림은 모두 {REPORT_IMAGE_BYTES // MB}MB까지입니다. 그림을 줄여 주세요")
    found = await session.scalars(select(QualitativeImage).options(undefer(QualitativeImage.content)).where(*own))
    school = SCHOOL_TYPE.get(tenant.school_type, SchoolType.UNIV4)
    return {"qualitative": {code: Written(t.doc, t.not_applicable, t.na_reason, {} if t.not_applicable else tables.printed(
                code, t.form, tenant.eval_year, school)) for code, t in texts.items()},
            "pictures": {str(i.id): Picture(i.content_type, i.width, i.height, i.content) for i in found},
            "unfinished": _settled(tenant, texts) < len(CODES)}


async def proof_zip(session: AsyncSession, tenant: Tenant) -> tuple[str, IO[bytes], dict]:
    """별첨2: (file name, the zip in a temporary file, what is in it), named and ordered as :func:`overview` shows it."""
    files = {str(f.id): f for f in await _files(session, tenant) if f.is_proof}
    if not files:
        raise QualitativeError("별첨2로 묶을 파일이 없습니다. 정성 실적 자료에서 파일을 올리고 \"증빙으로 포함\"을 켜 주세요")
    out = tempfile.TemporaryFile()  # noqa: SIM115 — the response closes it
    try:
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as made:
            for folder in bundle(listed(tenant), _proofs(files.values()), tenant.name):
                for name, proof in folder.files:
                    content = await session.scalar(select(QualitativeFile.content).where(
                        QualitativeFile.id == files[proof.id].id, QualitativeFile.tenant_id == tenant.id))
                    how = zipfile.ZIP_STORED if name.lower().endswith(COMPRESSED) else zipfile.ZIP_DEFLATED
                    await run_in_threadpool(made.writestr, f"{folder.name}/{name}", content, how)
        out.seek(0)
    except BaseException:
        out.close()
        raise
    return zip_name(session, tenant), out, {"files": len(files)}


def file_out(f: QualitativeFile) -> dict:
    return {"id": str(f.id), "file_name": f.file_name, "size_bytes": f.size_bytes, "is_proof": f.is_proof,
            "report_page": f.report_page, "ai_allowed": f.ai_allowed, "created_at": f.created_at}


async def _last_year(session: AsyncSession, tenant: Tenant, code: str) -> QualitativeText | None:
    """The text of the year before, when there is something in it to take over."""
    text = await session.scalar(select(QualitativeText).where(
        QualitativeText.tenant_id == tenant.id, QualitativeText.code == code,
        QualitativeText.eval_year == tenant.eval_year - 1).execution_options(all_years=True))
    return text if text and (docs.has_content(text.doc) or text.na_reason.strip()) else None


def _tables_out(tenant: Tenant, code: str, text: QualitativeText | None) -> dict:
    """``form`` is None where there is no 별첨1 표 입력, ``rule`` where the table has no 30% 규정."""
    if not asks_tables(tenant, code):
        return {"form": None, "rule": None}
    rule = rule_of(tenant)
    return {"form": tables.whole(code, text.form if text else {}),
            "rule": {"exists": rule.exists, "text": rule.text} if code == tables.WITH_RULE else None}


async def _out(session: AsyncSession, tenant: Tenant, code: str, text: QualitativeText | None, files: list) -> dict:
    editor = await session.get(User, text.updated_by) if text and text.updated_by else None
    return {
        "doc": text.doc if text else docs.EMPTY,
        "not_applicable": bool(text and text.not_applicable), "na_reason": text.na_reason if text else "",
        "done": bool(text and text.done_at), "version": text.version if text else 0,
        "state": _state(tenant, text, len(files)), **_tables_out(tenant, code, text),
        "updated_at": text.updated_at if text and text.version else None, "updated_by": editor.name if editor else None,
    }


async def detail(session: AsyncSession, tenant: Tenant, code: str) -> dict:
    _known(code)
    text = await session.scalar(select(QualitativeText).where(
        QualitativeText.tenant_id == tenant.id, QualitativeText.code == code))
    files, last = await _files(session, tenant, code), await _last_year(session, tenant, code)
    return {**next(i for i in listed(tenant) if i["code"] == code), **await _out(session, tenant, code, text, files),
            "files": [file_out(f) for f in files], "last_year": last.eval_year if last else None}


# ───────────── the text ─────────────


async def _hold(session: AsyncSession, tenant: Tenant, code: str, version: int) -> QualitativeText:
    """The row to change, held until the end of the request."""
    await session.execute(pg_insert(QualitativeText).values(
        tenant_id=tenant.id, eval_year=tenant.eval_year, code=_known(code),
    ).on_conflict_do_nothing(constraint="uq_qualitative_text"))
    text = await session.scalar(select(QualitativeText).where(
        QualitativeText.tenant_id == tenant.id, QualitativeText.code == code,
    ).with_for_update().execution_options(populate_existing=True))
    if text.version != version:
        raise Conflict("다른 사람이 이 지표를 먼저 저장했습니다. 쓰던 내용을 복사해 두고 화면을 새로 고친 뒤 다시 저장하세요")
    return text


async def _with_own_images(session: AsyncSession, tenant: Tenant, doc: dict) -> dict:
    ids = docs.image_ids(doc)
    if len(ids) > IMAGES:
        raise QualitativeError(f"그림은 지표마다 {IMAGES}개까지 넣을 수 있습니다")
    if not ids:
        return doc
    own = {str(i) for i in await session.scalars(select(QualitativeImage.id).where(
        QualitativeImage.tenant_id == tenant.id, QualitativeImage.id.in_([uuid.UUID(i) for i in ids])))}
    return docs.replace_images(doc, {i: i for i in own})


async def _changed(session: AsyncSession, tenant: Tenant, text: QualitativeText, user: User) -> dict:
    text.version += 1
    text.updated_by = user.id
    await session.flush()
    await session.refresh(text, ["updated_at"])
    return await _out(session, tenant, text.code, text, await _files(session, tenant, text.code))


async def save(session: AsyncSession, tenant: Tenant, code: str, version: int, doc: dict, not_applicable: bool,
               reason: str, user: User, form: dict | None = None, rule: tables.Rule | None = None) -> dict:
    """What is on the screen. 완료 stays only while nothing of it changed. ``form`` and ``rule`` (별첨1 표 입력) are None when
    they are not sent; the rule comes only when it was changed here, as 종합 판정 can change it too."""
    try:
        cleaned = await _with_own_images(session, tenant, docs.clean(doc))
        numbers = tables.clean(code, form) if form is not None and asks_tables(tenant, code) else None
    except (docs.DocError, tables.TableError) as exc:
        raise QualitativeError(str(exc)) from exc
    reason = docs.UNPRINTABLE.sub("", reason)
    if len(reason) > REASON_LIMIT:
        raise QualitativeError(f"사유는 {REASON_LIMIT:,}자까지 쓸 수 있습니다")
    text = await _hold(session, tenant, code, version)
    if numbers is None:
        numbers = text.form
    if rule is None or code != tables.WITH_RULE or not asks_tables(tenant, code):
        rule = rule_of(tenant)
    new = (cleaned, not_applicable, reason, numbers, rule)
    if (text.doc, text.not_applicable, text.na_reason, text.form, rule_of(tenant)) == new:
        return await _out(session, tenant, code, text, await _files(session, tenant, code))
    text.doc, text.not_applicable, text.na_reason, text.form = cleaned, not_applicable, reason, numbers
    tenant.video30_rule_exists, tenant.video30_rule_text = rule.exists, rule.text or None
    text.done_at = text.done_by = None
    return await _changed(session, tenant, text, user)


async def mark_done(session: AsyncSession, tenant: Tenant, code: str, version: int, done: bool, user: User) -> dict:
    """완료로 표시, or taking it back."""
    text = await _hold(session, tenant, code, version)
    if done and text.not_applicable and not text.na_reason.strip():
        raise QualitativeError("사유가 있어야 \"해당없음\"으로 인정됩니다")
    if done and not text.not_applicable and not docs.has_content(text.doc):
        raise QualitativeError("내용을 쓴 뒤에 완료로 표시할 수 있습니다")
    if done and not text.not_applicable and (empty := _missing(tenant, text)):
        raise QualitativeError(f"별첨1 표에 비어 있는 곳이 {empty}군데 있습니다")
    text.done_at, text.done_by = (datetime.now(timezone.utc), user.id) if done else (None, None)
    if done:
        await _drop_unused_images(session, tenant)
    return await _changed(session, tenant, text, user)


async def copy_last_year(session: AsyncSession, tenant: Tenant, code: str, version: int, user: User) -> dict:
    """The text of the year before in place of this one, to be edited; that year keeps its own (WO-33, 7). Of its 별첨1 표 only
    the names of the 비목 and the programs come along, into a table that is still empty: the numbers are of that year."""
    text, last = await _hold(session, tenant, code, version), await _last_year(session, tenant, code)
    if last is None:
        raise QualitativeError(f"{tenant.eval_year - 1}년에 쓴 내용이 없습니다")
    new_ids = {}
    i = QualitativeImage
    for old in dict.fromkeys(docs.image_ids(last.doc)):
        new = uuid.uuid4()
        columns = (i.content_type, i.width, i.height, i.size_bytes, i.sha256, i.content)
        made = await session.execute(pg_insert(i).from_select(
            ["id", "tenant_id", "eval_year", "uploaded_by", *(c.key for c in columns)],
            select(literal(new, i.id.type), i.tenant_id, literal(tenant.eval_year, i.eval_year.type),
                   i.uploaded_by, *columns).where(i.id == uuid.UUID(old), i.tenant_id == tenant.id)
            .execution_options(all_years=True)).execution_options(all_years=True))
        if made.rowcount:
            new_ids[old] = str(new)
    text.doc = docs.replace_images(last.doc, new_ids)
    text.not_applicable, text.na_reason = last.not_applicable, last.na_reason
    text.form = text.form or tables.names_of(code, last.form)
    text.done_at = text.done_by = None
    return await _changed(session, tenant, text, user)


# ───────────── the pictures in the texts ─────────────


async def add_image(session: AsyncSession, tenant: Tenant, content: bytes, user: User) -> QualitativeImage:
    if len(content) > IMAGE_BYTES:
        raise QualitativeError(f"그림은 {IMAGE_BYTES // MB}MB까지 넣을 수 있습니다")
    found = pictures.read(content)
    if found is None:
        raise QualitativeError("PNG 또는 JPG 그림만 넣을 수 있습니다")
    kind, width, height = found
    image = QualitativeImage(tenant_id=tenant.id, eval_year=tenant.eval_year, content_type=kind, width=width,
                             height=height, size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest(),
                             content=content, uploaded_by=user.id)
    session.add(image)
    await session.flush()
    return image


async def image(session: AsyncSession, tenant_id, image_id: uuid.UUID) -> QualitativeImage:
    """Of any 평가연도: a picture on the page is asked for without the year on the screen."""
    found = await session.scalar(select(QualitativeImage).options(undefer(QualitativeImage.content)).where(
        QualitativeImage.id == image_id, QualitativeImage.tenant_id == tenant_id).execution_options(all_years=True))
    if found is None:
        raise NotFound("그림을 찾을 수 없습니다")
    return found


async def _drop_unused_images(session: AsyncSession, tenant: Tenant) -> None:
    used = {uuid.UUID(i) for t in (await _texts(session, tenant)).values() for i in docs.image_ids(t.doc)}
    await session.execute(delete(QualitativeImage).where(
        QualitativeImage.tenant_id == tenant.id, QualitativeImage.id.not_in(used),
        QualitativeImage.created_at < datetime.now(timezone.utc) - KEEP_UNUSED))


# ───────────── the attached files ─────────────


async def add_file(session: AsyncSession, tenant: Tenant, code: str, name: str, content: bytes, content_type: str | None,
                   user: User) -> QualitativeFile:
    _known(code)
    try:
        name, kind = checked_file(name, content, content_type, EXTENSIONS)
    except ClaimError as exc:
        raise QualitativeError(str(exc)) from exc
    if len(await _files(session, tenant, code)) >= FILES:
        raise QualitativeError(f"파일은 지표마다 {FILES}개까지 올릴 수 있습니다. 여러 개는 zip 하나로 묶어 주세요")
    f = QualitativeFile(tenant_id=tenant.id, eval_year=tenant.eval_year, code=code, file_name=name, content_type=kind,
                        size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), content=content,
                        uploaded_by=user.id)
    session.add(f)
    await session.flush()
    await session.refresh(f, ["is_proof", "report_page", "ai_allowed", "created_at"])
    return f


async def get_file(session: AsyncSession, tenant: Tenant, file_id: uuid.UUID, *, with_content: bool = False) -> QualitativeFile:
    stmt = select(QualitativeFile).where(QualitativeFile.id == file_id, QualitativeFile.tenant_id == tenant.id)
    f = await session.scalar(stmt.options(undefer(QualitativeFile.content)) if with_content else stmt)
    if f is None:
        raise NotFound("파일을 찾을 수 없습니다")
    return f


async def change_file(session: AsyncSession, tenant: Tenant, file_id: uuid.UUID, changes: dict, user: User) -> QualitativeFile:
    """``changes``: is_proof, report_page, ai_allowed with no_personal_data."""
    f = await get_file(session, tenant, file_id)
    if "is_proof" in changes:
        f.is_proof = changes["is_proof"]
    if "report_page" in changes:
        page = changes["report_page"]
        if page is not None and not 1 <= page <= MAX_PAGE:
            raise QualitativeError(f"쪽수는 1부터 {MAX_PAGE:,}까지 적을 수 있습니다")
        f.report_page = page
    if "ai_allowed" in changes:
        allowed = changes["ai_allowed"]
        if allowed and not changes.get("no_personal_data"):
            raise QualitativeError("이 파일에 학생 개인정보가 없음을 먼저 확인해 주세요")
        f.ai_allowed = allowed
        f.no_personal_data_at, f.no_personal_data_by = (datetime.now(timezone.utc), user.id) if allowed else (None, None)
    await session.flush()
    return f
