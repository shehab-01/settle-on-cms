"""소명 입력 (WO-08, wireframe screen 08): list who a 소명 can apply to, preview a changed set, save it, keep evidence.

Ported from settleon-NRF ``app/services/claims.py`` (sync) to the CMS's async session.

- 언어 신입 ①~⑩, 재학 ①~⑨ and 중도탈락 C-1 소명내용 1~3 are code claims (``exemption_records``). Saving replaces
  the indicator's set, as a form (2) / (8) upload does; unchanged rows keep their upload source and 증빙 ID.
- 등록금 and 법령교육 소명 are a flag on the form (6) / (7) rows (비고 '소명'), with a 사유 and a 메모 (WO-V2, decision
  #129). A later upload of the form replaces them, like every other edit. A 법령교육 소명 for a student without a
  form (7) row (WO-V3) uses the key ``NO_ROW``; it is kept in ``exemption_records``, so an upload leaves it alone.
- The 사회통합프로그램·사전평가 code can carry a 사전평가 점수 (WO-R4). It is compared with the rule and shown as 기준
  미달 when below; it never blocks a save. Another code drops it. The 신입 자체평가 code takes an 어학연수 수료일 the same
  way; one outside the 인정 기간 is not counted.
- Evidence files belong to (indicator, 학번), so they survive a replaced 소명 set.

A save recalculates the school's result. ``view(..., proposed=...)`` computes the values for a set without saving
(the screen's 소명 전 / 소명 후 preview). Nothing here changes a 소명 전 value.
"""

from __future__ import annotations

import dataclasses
import hashlib
import mimetypes
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from pathlib import PurePath

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.services.ieqas_recalc import context_for, load_data, load_ruleset
from api.services.ieqas_undo import hidden_claims
from ieqas.calc.dropout import DropoutClaimIn, dropped_in_window
from ieqas.calc.language import (
    LangClaimIn,
    LangStudentRow,
    completion_code,
    completion_window,
    english_scores,
    enrolled_population,
    new_population,
    pretest_code,
    pretest_rule,
)
from ieqas.calc.verdict import LABELS
from ieqas.core.decimal_utils import format_decimal
from ieqas.core.terms import normalize_term
from ieqas.calc.law_edu import LawAttendanceIn
from ieqas.domain import (
    CLAIM_CODES,
    CLAIM_EDITABLE,
    CLAIM_HIDDEN,
    CLAIM_SOURCE_MANUAL,
    ROW_CLAIM_OTHER,
    ROW_CLAIM_REASONS,
    Indicator,
    claim_label,
)
from ieqas.pipeline import TenantData, calculate, jsonable, stage_dict
from models import ClaimEvidenceFile, ExemptionRecord, LawEducationCompletion, Tenant, TuitionRecord

LANG_INDICATORS = (Indicator.LANG_NEW, Indicator.LANG_ENROLLED)
CLAIM_INDICATORS = (Indicator.LANG_NEW, Indicator.LANG_ENROLLED, Indicator.DROPOUT, Indicator.TUITION,
                    Indicator.LAW_EDU)
ROW_CLAIMS = (Indicator.TUITION, Indicator.LAW_EDU)  # 소명 is a flag on the form row: (학번, 학기 | 프로그램ID)

NO_ROW = "@none"  # the key of a 법령교육 소명 without a form (7) row

PRETEST_MAX = 100  # 사전평가 is marked out of 100

EVIDENCE_MAX_BYTES = 20 * 1024 * 1024
EVIDENCE_EXTENSIONS = ("pdf", "jpg", "jpeg", "png", "gif", "hwp", "hwpx", "doc", "docx", "xls", "xlsx", "zip")


class ClaimError(ValueError):
    pass


@dataclass(frozen=True)
class ClaimEdit:
    """A code claim (언어 / 중도탈락)."""

    student_no: str
    code: int
    other_reason: str | None = None
    term: str | None = None
    pretest_score: Decimal | None = None
    completed_on: date | None = None


@dataclass(frozen=True)
class RowClaim:
    """A 소명 on a form row: 등록금 (학번, 학기) or 법령교육 (학번, 프로그램ID or NO_ROW), with its 사유 and 메모."""

    student_no: str
    key: str
    reason: int | None = None
    memo: str | None = None

    def text(self, indicator: str) -> str:
        """For the audit log: '학번 · 학기 · 사유 (메모)'."""
        out = " · ".join(p for p in (self.student_no, "이수 행 없음" if self.key == NO_ROW else self.key,
                                     claim_label(indicator, self.reason)) if p)
        return f"{out} ({self.memo})" if self.memo else out


def _scope(model, tenant: Tenant) -> tuple:
    return (model.tenant_id == tenant.id, model.course_type == tenant.course_type)


def check_indicator(indicator: str) -> str:
    if indicator not in CLAIM_INDICATORS:
        raise ClaimError(f"소명을 입력할 수 없는 지표입니다: {indicator} (가능: {', '.join(CLAIM_INDICATORS)})")
    return indicator


def _validate(indicator: str, claims: list[ClaimEdit], score_code: int | None,
              date_code: int | None) -> list[ClaimEdit]:
    """``score_code`` takes a 사전평가 점수 and ``date_code`` an 어학연수 수료일; any other code drops them."""
    table = CLAIM_CODES[indicator]
    seen: set[str] = set()
    out = []
    for c in claims:
        no = c.student_no.strip()
        if not no:
            raise ClaimError("학번이 비어 있습니다")
        if no in seen:
            raise ClaimError(f"{no}: 한 학생에 소명은 하나만 입력합니다")
        if c.code not in table:
            raise ClaimError(f"{no}: 소명 코드는 1~{max(table)}입니다 ({c.code})")
        term = c.term
        if term:
            term = normalize_term(term)
            if term is None:
                raise ClaimError(f"{no}: 연도/학기 형식이 아닙니다 ({c.term})")
        score = c.pretest_score if c.code == score_code else None
        if score is not None:
            if not (score.is_finite() and 0 <= score <= PRETEST_MAX):
                raise ClaimError(f"{no}: 사전평가 점수는 0~{PRETEST_MAX}점입니다")
            if score != score.quantize(Decimal("0.01")):
                raise ClaimError(f"{no}: 사전평가 점수는 소수점 둘째 자리까지 입력합니다")
        seen.add(no)
        out.append(ClaimEdit(no, c.code, (c.other_reason or "").strip() or None, term, score,
                             c.completed_on if c.code == date_code else None))
    return out


def _row_keys(indicator: str, data: TenantData) -> set[tuple[str, str]]:
    if indicator == Indicator.TUITION:
        return {(t.student_no, t.semester) for t in data.tuition}
    return {(a.student_no, a.program_id) for a in data.law_attendance if a.has_row}


def _validate_rows(indicator: str, rows: list[RowClaim], data: TenantData, *,
                   saving: bool = False) -> dict[tuple[str, str], RowClaim]:
    """The proposed 소명 by row key. What is only half entered (기타 without a 메모) is refused when saving."""
    known = _row_keys(indicator, data)
    what = "학기" if indicator == Indicator.TUITION else "프로그램"
    reasons = ROW_CLAIM_REASONS[indicator]
    out: dict[tuple[str, str], RowClaim] = {}
    for r in rows:
        value = r.key.strip()
        if indicator == Indicator.TUITION:
            value = normalize_term(value) or value
        key = (r.student_no.strip(), value)
        no_row = indicator == Indicator.LAW_EDU and value == NO_ROW
        if no_row and key[0] not in data.students:
            raise ClaimError(f"{key[0]}: 학생 기본정보(양식 1)에 없는 학번입니다")
        if not no_row and key not in known:
            raise ClaimError(f"{key[0]}: 업로드된 양식에 없는 {what}입니다 ({r.key})")
        if r.reason is not None and r.reason not in reasons:
            raise ClaimError(f"{key[0]}: 소명 사유는 1~{max(reasons)}입니다 ({r.reason})")
        memo = (r.memo or "").strip() or None
        if saving and r.reason == ROW_CLAIM_OTHER and not memo:
            raise ClaimError(f"{key[0]}: 소명 사유가 기타이면 메모를 적어야 합니다")
        if saving and no_row and r.reason is None:
            raise ClaimError(f"{key[0]}: 이수 행이 없는 학생은 소명 사유를 골라야 저장할 수 있습니다")
        out[key] = RowClaim(*key, r.reason, memo)
    return out


async def _records(session: AsyncSession, tenant: Tenant, indicator: str) -> list[ExemptionRecord]:
    return list((await session.scalars(select(ExemptionRecord).where(
        *_scope(ExemptionRecord, tenant), ExemptionRecord.indicator == indicator,
        ExemptionRecord.status != CLAIM_HIDDEN).order_by(
        ExemptionRecord.student_no, ExemptionRecord.id))).all())


def _apply(data: TenantData, indicator: str, claims: list[ClaimEdit], refs: dict[str, str | None]) -> None:
    """Put a proposed code-claim set into the loaded data, as load_data would have read it."""
    def has_evidence(no: str) -> bool:
        return bool(refs.get(no)) or (indicator, no) in data.evidence

    if indicator == Indicator.DROPOUT:
        data.claims_dropout = [DropoutClaimIn(c.student_no, c.code, c.term, c.other_reason, has_evidence(c.student_no))
                               for c in claims]
        return
    lang = [LangClaimIn(c.student_no, c.code, other_reason=c.other_reason, has_evidence=has_evidence(c.student_no),
                        pretest_score=c.pretest_score, completed_on=c.completed_on) for c in claims]
    if indicator == Indicator.LANG_NEW:
        data.claims_new = lang
    else:
        data.claims_enrolled = lang


def _apply_rows(data: TenantData, indicator: str, claims: dict[tuple[str, str], RowClaim]) -> None:
    def marked(row, key: str):
        c = claims.get((row.student_no, key))
        return dataclasses.replace(row, is_claim=c is not None, claim_reason=c.reason if c else None,
                                   claim_memo=c.memo if c else None)

    if indicator == Indicator.TUITION:
        data.tuition = [marked(t, t.semester) for t in data.tuition]
        return
    rows = [marked(a, a.program_id) for a in data.law_attendance if a.has_row]
    for c in claims.values():
        if c.key == NO_ROW:
            rows.append(LawAttendanceIn(len(rows) + 1, c.student_no, "", True, True,
                                        (Indicator.LAW_EDU, c.student_no) in data.evidence, c.reason, c.memo,
                                        has_row=False))
    data.law_attendance = rows


async def _evidence(session: AsyncSession, tenant: Tenant, indicator: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for f in (await session.scalars(select(ClaimEvidenceFile).where(
            *_scope(ClaimEvidenceFile, tenant), ClaimEvidenceFile.indicator == indicator).order_by(
            ClaimEvidenceFile.created_at, ClaimEvidenceFile.id))).all():
        out.setdefault(f.student_no, []).append(evidence_out(f))
    return out


async def view(session: AsyncSession, tenant: Tenant, indicator: str, *, proposed: list[ClaimEdit] | None = None,
               proposed_rows: list[RowClaim] | None = None) -> dict:
    """The 소명 screen for one indicator. With ``proposed`` / ``proposed_rows`` nothing is saved."""
    check_indicator(indicator)
    rules = await load_ruleset(session, tenant)
    ctx = context_for(tenant, rules)
    data = await load_data(session, tenant, rules)
    editable_codes = indicator in CLAIM_EDITABLE
    records = await _records(session, tenant, indicator) if editable_codes else []
    refs = {r.student_no: r.evidence_ref for r in records}
    score_code = pretest_code(indicator, rules) if indicator in LANG_INDICATORS else None
    date_code = completion_code(indicator, rules)
    preview = False
    if editable_codes and proposed is not None:
        proposed = _validate(indicator, proposed, score_code, date_code)
        _apply(data, indicator, proposed, refs)
        current = {c.student_no: c for c in proposed}
        preview = True
    else:
        current = {r.student_no: ClaimEdit(r.student_no, r.code, r.other_reason, r.term, r.pretest_score,
                                            r.completed_on) for r in records}
    if indicator in ROW_CLAIMS and proposed_rows is not None:
        _apply_rows(data, indicator, _validate_rows(indicator, proposed_rows, data))
        preview = True
    sources = {r.student_no: r.source for r in records}

    outcome = calculate(data, ctx).outcomes.get(indicator)
    if outcome is None:
        raise ClaimError("이 트랙에는 없는 지표입니다")
    evidence = await _evidence(session, tenant, indicator)

    def person(no: str) -> dict:
        s = data.students.get(no)
        if s is None:
            return {"student_no": no, "name": None, "in_roster": False}
        return {"student_no": no, "name": s.name, "in_roster": True, "department": s.department,
                "nationality": s.nationality, "entry_track": s.entry_track, "admission_kind": s.admission_kind,
                "admission_term": s.admission_term, "enrollment_status": s.enrollment_status,
                "status_changed_on": s.status_changed_on}

    def claim_fields(no: str) -> dict:
        c = current.get(no)
        return {"code": c.code if c else None, "other_reason": c.other_reason if c else None,
                "term": c.term if c else None, "source": sources.get(no, CLAIM_SOURCE_MANUAL) if c else None,
                "evidence_ref": refs.get(no) if c else None, "evidence": evidence.get(no, [])}

    if indicator in LANG_INDICATORS:
        def pretest(no: str) -> dict:
            """What the screen needs before a score or a date is typed: this student's minimum and 인정 기간."""
            s = data.students.get(no)
            rule = pretest_rule(indicator, s, rules) if s is not None and score_code is not None else None
            window = completion_window(s, rules) if s is not None and date_code is not None else None
            c = current.get(no)
            return {"pretest_score": format_decimal(c.pretest_score) if c else None,
                    "pretest_min": format_decimal(rule.value) if rule else None,
                    "completed_on": c.completed_on if c else None,
                    "completion_from": window[0] if window else None, "completion_to": window[1] if window else None}

        rows = list(outcome.rows)
        if not rows:  # no scores and no 소명 yet: still list the population so 소명 can be entered
            members = (new_population if indicator == Indicator.LANG_NEW else enrolled_population)(data.students, ctx)
            rows = [LangStudentRow(no, col) for no, col in members.items()]
        listed = {r.student_no for r in rows}
        out_rows = [{**person(r.student_no), **asdict(r), **claim_fields(r.student_no), **pretest(r.student_no),
                     "outside": False, "seq": i}
                    for i, r in enumerate(rows, 1)]
        out_rows += [{**person(no), **claim_fields(no), **pretest(no), "outside": True, "claim_status": "outside",
                      "notes": ["대상 명단(신입·재학 모수)에 없는 학생"]}
                     for no in current if no not in listed]
    elif indicator == Indicator.DROPOUT:
        start = rules.date("DROPOUT_PERIOD", param="window_start")
        end = rules.date("DROPOUT_PERIOD", param="window_end")
        claim_rows = {r.student_no: r for r in outcome.rows}
        dropped = [s.student_no for s in data.students.values() if dropped_in_window(s, start, end)]
        listed = [r.student_no for r in outcome.rows]  # 학기 order (WO-V4)
        order = [*dict.fromkeys(listed), *(no for no in dropped if no not in current)]
        out_rows = []
        for no in order:
            r = claim_rows.get(no)
            out_rows.append({**person(no), **claim_fields(no), "dropped_in_window": no in dropped,
                             "seq": listed.index(no) + 1 if r else None,
                             "counted": bool(r and r.counted), "needs_evidence": bool(r and r.needs_evidence), "notes": list(r.notes) if r else [],
                             "claim_status": ("counted" if r.counted else "not_counted") if r else None})
    elif indicator == Indicator.TUITION:
        # 소명 candidates: rows the 소명 전 value leaves out, plus the rows already marked
        out_rows = [{**person(r.student_no), "row_no": r.row_no, "key": r.semester, "semester": r.semester, "seq": i,
                     "claimed": r.is_claim, "reason": r.claim_reason, "memo": r.claim_memo, "included_before": r.included_before, "counted": r.included_after,
                     "needs_evidence": r.needs_evidence,
                     "notes": [*r.reasons, *r.warnings], "evidence": evidence.get(r.student_no, []),
                     "claim_status": ("counted" if r.included_after else "not_counted") if r.is_claim else None}
                    for i, r in enumerate(outcome.rows, 1) if r.is_claim or not r.included_before]
    else:  # law_edu
        statuses = outcome.after.detail.get("claim_status", {})
        counted_before = {a.student_no for a in outcome.attendance if a.counted_before}
        out_rows = []
        for i, a in enumerate(outcome.attendance, 1):
            if not a.is_claim and (a.counted_before or a.student_no in counted_before):
                continue  # already counted (here or through another program): a 소명 changes nothing
            st = statuses.get(a.student_no) if a.is_claim else None
            out_rows.append({**person(a.student_no), "row_no": a.row_no, "seq": i,
                             "key": a.program_id if a.has_row else NO_ROW, "has_row": a.has_row,
                             "program_id": a.program_id, "completed": a.completed, "claimed": a.is_claim,
                             "reason": a.claim_reason, "memo": a.claim_memo,
                             "included_before": a.counted_before, "counted": a.counted_after,
                             "needs_evidence": a.needs_evidence,
                             "notes": list(dict.fromkeys([*a.reasons, *([st["note"]] if st and st.get("note") else [])])),
                             "evidence": evidence.get(a.student_no, []),
                             "claim_status": st["status"] if st else None})
        with_row = {a.student_no for a in outcome.attendance}
        out_rows += [{**person(no), "row_no": None, "seq": None, "key": NO_ROW, "has_row": False, "program_id": "",
                      "completed": False, "claimed": False, "reason": None, "memo": None, "included_before": False,
                      "counted": False, "notes": ["명단에 이수 행 없음"], "evidence": evidence.get(no, []),
                      "claim_status": None} for no in outcome.population if no not in with_row]

    return jsonable({
        "indicator": indicator, "label": LABELS.get(indicator, indicator),
        "editable": True, "kind": "row" if indicator in ROW_CLAIMS else "code",
        "codes": [{"code": k, "label": v} for k, v in CLAIM_CODES.get(indicator, {}).items()],
        "english_scores": english_scores(ctx) if indicator in LANG_INDICATORS else [],
        "pretest_code": score_code, "completion_code": date_code,
        "notices": [rules.text("CLAIM_NOTICE", variant=v) for v in
                    (("lang", "evidence") if indicator in LANG_INDICATORS else ("evidence",))
                    if rules.has("CLAIM_NOTICE", variant=v)],
        "reasons": [{"code": k, "label": v} for k, v in ROW_CLAIM_REASONS.get(indicator, {}).items()],
        "before": stage_dict(outcome.before), "after": stage_dict(outcome.after),
        "summary": outcome.after.detail.get("claims"), "rows": out_rows, "preview": preview,
        "hidden": await hidden_claims(session, tenant, indicator),  # 대상 아님 (WO-U5)
    })


def _claim_dict(c: ExemptionRecord | ClaimEdit) -> dict:
    out = {"code": c.code, "other_reason": c.other_reason, "term": c.term}
    if c.pretest_score is not None:
        out["pretest_score"] = str(c.pretest_score.quantize(Decimal("0.01")))
    if c.completed_on is not None:
        out["completed_on"] = c.completed_on.isoformat()
    return out


async def save(session: AsyncSession, tenant: Tenant, indicator: str, claims: list[ClaimEdit]) -> tuple[dict, dict]:
    """Replace a code-claim set. Returns (before, after) by 학번 for the audit log. The caller recalculates."""
    check_indicator(indicator)
    if indicator not in CLAIM_EDITABLE:
        raise ClaimError("이 지표의 소명은 양식 행에 표시합니다")
    rules = await load_ruleset(session, tenant)
    score_code = pretest_code(indicator, rules) if indicator in LANG_INDICATORS else None
    claims = _validate(indicator, claims, score_code, completion_code(indicator, rules))
    existing = {r.student_no: r for r in await _records(session, tenant, indicator)}
    before = {no: _claim_dict(r) for no, r in existing.items()}
    after = {c.student_no: _claim_dict(c) for c in claims}
    await session.execute(delete(ExemptionRecord).where(*_scope(ExemptionRecord, tenant),
                                                        ExemptionRecord.indicator == indicator,
                                                        ExemptionRecord.status != CLAIM_HIDDEN))
    for c in claims:
        old = existing.get(c.student_no)
        unchanged = old is not None and _claim_dict(old) == _claim_dict(c)
        session.add(ExemptionRecord(
            tenant_id=tenant.id, course_type=tenant.course_type, indicator=indicator, student_no=c.student_no,
            code=c.code, other_reason=c.other_reason, term=c.term, pretest_score=c.pretest_score,
            completed_on=c.completed_on,
            evidence_ref=old.evidence_ref if old else None,
            status=old.status if unchanged else "claimed", source=old.source if unchanged else CLAIM_SOURCE_MANUAL,
        ))
    await session.flush()
    return before, after


async def save_rows(session: AsyncSession, tenant: Tenant, indicator: str,
                    rows: list[RowClaim]) -> tuple[list[str], list[str]]:
    """Set the 소명, 사유 and 메모 of the form (6) / (7) rows: on for the given keys, off for the rest.
    Returns what changed as (before, after) texts for the audit log. The caller recalculates.
    """
    check_indicator(indicator)
    if indicator not in ROW_CLAIMS:
        raise ClaimError("이 지표의 소명은 소명 코드로 입력합니다")
    rules = await load_ruleset(session, tenant)
    claims = _validate_rows(indicator, rows, await load_data(session, tenant, rules), saving=True)
    model = TuitionRecord if indicator == Indicator.TUITION else LawEducationCompletion
    before, after = [], []

    def changed(old: RowClaim | None, new: RowClaim | None) -> bool:
        if old == new:
            return False
        before.extend([old.text(indicator)] if old else [])
        after.extend([new.text(indicator)] if new else [])
        return True

    for rec in (await session.scalars(select(model).where(model.tenant_id == tenant.id))).all():
        key = (rec.student_no, (rec.semester or "") if model is TuitionRecord else (rec.session_no or ""))
        new = claims.get(key)
        if changed(RowClaim(*key, rec.claim_reason, rec.claim_memo) if rec.is_claim else None, new):
            rec.is_claim = new is not None
            rec.claim_reason, rec.claim_memo = (new.reason, new.memo) if new else (None, None)
    if indicator == Indicator.LAW_EDU:
        stored = {r.student_no: r for r in await _records(session, tenant, indicator)}
        wanted = {c.student_no: c for c in claims.values() if c.key == NO_ROW}
        for no in sorted(stored.keys() | wanted.keys()):
            old, new = stored.get(no), wanted.get(no)
            if not changed(RowClaim(no, NO_ROW, old.code, old.other_reason) if old else None, new):
                continue
            if new is None:
                await session.delete(old)
            elif old is None:
                session.add(ExemptionRecord(tenant_id=tenant.id, course_type=tenant.course_type, indicator=indicator,
                                            student_no=no, code=new.reason, other_reason=new.memo,
                                            source=CLAIM_SOURCE_MANUAL))
            else:
                old.code, old.other_reason = new.reason, new.memo
    await session.flush()
    return sorted(before), sorted(after)


async def overview(session: AsyncSession, tenant: Tenant) -> list[dict]:
    """소명 counts per indicator for the tabs of the 소명 screen."""
    rules = await load_ruleset(session, tenant)
    calc = calculate(await load_data(session, tenant, rules), context_for(tenant, rules))
    out = []
    for key in CLAIM_INDICATORS:
        outcome = calc.outcomes.get(key)
        if outcome is None:
            continue
        summary = outcome.after.detail.get("claims") or {"total": 0, "counted": 0, "no_evidence": 0, "pending": 0}
        out.append({"indicator": key, "label": LABELS.get(key, key),
                    "kind": "row" if key in ROW_CLAIMS else "code", **jsonable(summary)})
    return out


# ───────────── evidence ─────────────


def evidence_out(f: ClaimEvidenceFile) -> dict:
    return jsonable({"id": str(f.id), "file_name": f.file_name, "size_bytes": f.size_bytes,
                     "content_type": f.content_type, "created_at": f.created_at})


def evidence_audit(f) -> dict:
    return {"id": str(f.id), "file_name": f.file_name, "size_bytes": f.size_bytes, "sha256": f.sha256}


def checked_file(file_name: str, content: bytes, content_type: str | None,
                 extensions: tuple[str, ...] = EVIDENCE_EXTENSIONS) -> tuple[str, str]:
    """(safe file name, content type) of an evidence upload, or ClaimError."""
    name = PurePath((file_name or "").replace("\\", "/")).name
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in extensions:
        raise ClaimError(f"증빙으로 받을 수 없는 파일 형식입니다: {name or '(이름 없음)'} "
                         f"(가능: {', '.join(extensions)})")
    if not content:
        raise ClaimError("빈 파일입니다")
    if len(content) > EVIDENCE_MAX_BYTES:
        raise ClaimError(f"증빙 파일은 {EVIDENCE_MAX_BYTES // (1024 * 1024)}MB까지 올릴 수 있습니다")
    return name, mimetypes.guess_type(name)[0] or content_type or "application/octet-stream"


async def add_evidence(session: AsyncSession, tenant: Tenant, indicator: str, student_no: str, file_name: str,
                       content: bytes, content_type: str | None, user_id) -> ClaimEvidenceFile:
    check_indicator(indicator)
    student_no = (student_no or "").strip()
    if not student_no:
        raise ClaimError("학번이 비어 있습니다")
    name, ctype = checked_file(file_name, content, content_type)
    f = ClaimEvidenceFile(tenant_id=tenant.id, course_type=tenant.course_type, indicator=indicator,
                          student_no=student_no, file_name=name, content_type=ctype, size_bytes=len(content),
                          sha256=hashlib.sha256(content).hexdigest(), content=content, uploaded_by=user_id)
    session.add(f)
    await session.flush()
    return f


async def get_evidence(session: AsyncSession, tenant: Tenant, evidence_id, *, with_content: bool = False):
    stmt = select(ClaimEvidenceFile).where(ClaimEvidenceFile.id == evidence_id,
                                           ClaimEvidenceFile.tenant_id == tenant.id)
    if with_content:
        from sqlalchemy.orm import undefer

        stmt = stmt.options(undefer(ClaimEvidenceFile.content))
    f = await session.scalar(stmt)
    if f is None:
        raise LookupError("증빙 파일을 찾을 수 없습니다")
    return f
