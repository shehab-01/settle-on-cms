"""Tenant baseline (대학 기준 설정) — the Rule Engine anchor.

GET /tenant/config  — current baseline that every judgment resolves against.
GET /tenant/years   — the 평가연도 selector: current, other and startable years (WO-Y1).
POST /tenant/years  — start entering a past year on a track (WO-Y3), or the next one as a 초안 (WO-Y6).
GET  /tenant/years/{year}/check   — 점검 before a 마감 (WO-R2).
POST /tenant/years/{year}/close   — 마감, with the warnings that were ticked (WO-U7, Y4; school admin).
POST /tenant/years/{year}/reopen  — 마감 해제 with a reason (WO-Y3; school admin).
POST /tenant/years/{year}/promote — a 초안 becomes the current 평가연도 (WO-Y9; school admin).
DELETE /tenant/years/{year}       — 초안 삭제 (WO-Y10).
GET  /tenant/years/closings       — every 마감 차수; /{id}/copy downloads its data (school admin, audited).
PUT /tenant/config  — update the baseline, then recalc every indicator so the
                      whole dashboard reflects the new school_type / cert status /
                      region / enrollment / domestic tuition immediately.

IEQAS v2.3 settings (WO-01, wireframe 대학 기준 설정): track, 시·도 (수도권 is derived from it),
기준일 options, the foreign-student counts and the official 불법체류 count. A nullable count sent as
null is cleared. Changing the track keeps the old 인증상태 in step (모니터링 = 인증, else 미인증) for the
pages that still read it. Every change is written to the audit log.

Phase 1-A has no auth; the tenant is the demo resolver (see api/deps).
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from api.deps import get_current_tenant_id, require_active, require_tenant_admin
from api.services import ieqas_vocab as vocab
from api.services.ieqas_recalc import load_ruleset, recalculate_quietly
from api.services import closing, draft, years
from api.services.years import YEAR_SETTINGS, has_rules, switch_year
from database import get_db
from models.domain import Student
from models.foundation import AuditLog, Tenant, User
from models.ieqas import YearClosing

router = APIRouter(prefix="/tenant", tags=["tenant"])

from api.config import DEFAULT_EVAL_YEAR

SCHOOL_TYPES = {"4YEAR", "COLLEGE", "GRAD_SCHOOL"}
CERT_STATUSES = {"CERTIFIED", "NOT_CERTIFIED"}
REGIONS = {"METRO", "NON_METRO"}
TRACKS = {"new", "monitoring", "survey"}
BASIS_OPTIONS = {"option1", "option2"}
CAMPUSES = {"main", "branch"}  # 본교, 분교
TEPS_BASES = {"form_326", "table_202"}
SIDO = (
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시", "세종특별자치시",
    "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도", "전라남도", "경상북도", "경상남도",
    "제주특별자치도",
)
CAPITAL_SIDO = {"서울특별시", "인천광역시", "경기도"}  # only when the year has no REGION_CAPITAL rule
V23_CHOICES = {"track": TRACKS, "tuition_basis_option": BASIS_OPTIONS, "law_basis_option": BASIS_OPTIONS,
               "new_teps_basis": TEPS_BASES, "sido": set(SIDO), "campus": CAMPUSES}
V23_COUNTS = ("enrolled_foreign_count", "total_foreign_count", "new_foreign_override_degree",
              "new_foreign_override_grad", "illegal_stay_count_official")
V23_FIELDS = (*V23_CHOICES, "law_exclude_leavers", *V23_COUNTS, "video30_rule_exists", "video30_rule_text")
V23_CLEARABLE = (*V23_COUNTS, "video30_rule_exists", "video30_rule_text")
SHARED = ("name", "school_type", "campus", "sido", "region")  # the school's own, the same for every year
AUDITED = ("name", "school_type", "certification_status", "region", "enrollment_count", "domestic_avg_net_tuition",
           "new_student_count", "eval_year", *V23_FIELDS)


class TenantConfig(BaseModel):
    slug: str
    name: str
    school_type: str
    certification_status: str
    region: str
    enrollment_count: int
    domestic_avg_net_tuition: float | None
    # 신입 유학생 수 (직전 2학기+당해 1학기 신·편입) — LANGUAGE(NEW) 분모.
    new_student_count: int | None = None
    # 평가연도 (null → 기본 평가연도).
    eval_year: int | None = None
    student_count: int = 0  # uploaded roster size (for the "채우기" hint; not the denominator)
    # IEQAS v2.3
    track: str = "monitoring"
    campus: str = "main"
    sido: str | None = None
    is_capital: bool = False
    tuition_basis_option: str = "option1"
    law_basis_option: str = "option1"
    law_exclude_leavers: bool = False
    new_teps_basis: str = "form_326"
    enrolled_foreign_count: int | None = None
    total_foreign_count: int | None = None
    new_foreign_override_degree: int | None = None
    new_foreign_override_grad: int | None = None
    illegal_stay_count_official: int | None = None
    video30_rule_exists: bool | None = None
    video30_rule_text: str | None = None
    sido_choices: list[str] = list(SIDO)


class TenantConfigUpdate(BaseModel):
    name: str | None = None
    school_type: str | None = None
    certification_status: str | None = None
    region: str | None = None
    enrollment_count: int | None = None
    domestic_avg_net_tuition: float | None = None
    new_student_count: int | None = None
    eval_year: int | None = None
    track: str | None = None
    campus: str | None = None
    sido: str | None = None
    tuition_basis_option: str | None = None
    law_basis_option: str | None = None
    law_exclude_leavers: bool | None = None
    new_teps_basis: str | None = None
    enrolled_foreign_count: int | None = None
    total_foreign_count: int | None = None
    new_foreign_override_degree: int | None = None
    new_foreign_override_grad: int | None = None
    illegal_stay_count_official: int | None = None
    video30_rule_exists: bool | None = None
    video30_rule_text: str | None = None


async def _capital_sidos(session: AsyncSession, tenant: Tenant) -> set[str]:
    rules = await load_ruleset(session, tenant)
    return set(rules.items("REGION_CAPITAL")) if rules.has("REGION_CAPITAL") else CAPITAL_SIDO


def _to_config(t: Tenant, student_count: int = 0, capital: set[str] = CAPITAL_SIDO) -> TenantConfig:
    return TenantConfig(
        slug=t.slug,
        name=t.name,
        school_type=t.school_type,
        certification_status=t.certification_status,
        region=t.region,
        enrollment_count=t.enrollment_count,
        domestic_avg_net_tuition=(
            float(t.domestic_avg_net_tuition)
            if t.domestic_avg_net_tuition is not None
            else None
        ),
        new_student_count=t.new_student_count,
        eval_year=t.eval_year if t.eval_year is not None else DEFAULT_EVAL_YEAR,
        student_count=student_count,
        is_capital=vocab.is_capital(t.sido, t.region, capital),
        **{f: getattr(t, f) for f in V23_FIELDS},
    )


def _apply_v23(tenant: Tenant, body: TenantConfigUpdate, capital: set[str]) -> None:
    """The v2.3 fields the request sent; a nullable count sent as null is cleared."""
    sent = body.model_fields_set
    for field, allowed in V23_CHOICES.items():
        value = getattr(body, field)
        if field in sent and value is not None:
            _validate(field, value, allowed)
            setattr(tenant, field, value)
    if body.sido is not None and "sido" in sent:
        tenant.region = "METRO" if body.sido in capital else "NON_METRO"
    if body.track is not None and "track" in sent:
        tenant.certification_status = years.certification_for(body.track)
    for field in V23_COUNTS:
        if field in sent:
            value = getattr(body, field)
            if value is not None and value < 0:
                raise HTTPException(status_code=422, detail=f"{field} must be >= 0")
            setattr(tenant, field, value)
    for field in ("law_exclude_leavers",):
        if field in sent and getattr(body, field) is not None:
            setattr(tenant, field, getattr(body, field))
    if "video30_rule_exists" in sent:
        tenant.video30_rule_exists = body.video30_rule_exists
    if "video30_rule_text" in sent:
        tenant.video30_rule_text = (body.video30_rule_text or "").strip() or None


def _plain(value):
    return float(value) if isinstance(value, Decimal) else value


def _changes(body: TenantConfigUpdate, now: dict) -> bool:
    """The request changes a setting other than the current 평가연도 (null clears only a V23_CLEARABLE one)."""
    sent = {f: getattr(body, f) for f in body.model_fields_set if f != "eval_year"}
    return any((v or None) != (now[f] or None) if f in V23_CLEARABLE else v is not None and v != now[f]
               for f, v in sent.items() if f in now)


async def _student_count(session: AsyncSession, tenant_id) -> int:
    return int(
        await session.scalar(
            select(func.count()).select_from(Student).where(Student.tenant_id == tenant_id)
        )
        or 0
    )


def _validate(field: str, value: str, allowed: set[str]) -> None:
    if value not in allowed:
        raise HTTPException(
            status_code=422,
            detail=f"invalid {field} '{value}' (allowed: {', '.join(sorted(allowed))})",
        )


class StartYear(BaseModel):
    year: int
    track: str
    tuition_basis_option: str | None = None  # a new year chooses its 기준일 too; None: as the current year
    law_basis_option: str | None = None


@router.get("/years")
async def get_years(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)) -> dict:
    return await years.overview(session, tenant_id)


@router.post("/years")
async def start_year(body: StartYear, session: AsyncSession = Depends(get_db),
                     tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_active)) -> dict:
    _validate("track", body.track, TRACKS)
    basis = {f: v for f in ("tuition_basis_option", "law_basis_option") if (v := getattr(body, f)) is not None}
    for field, value in basis.items():
        _validate(field, value, BASIS_OPTIONS)
    after = {"eval_year": body.year, "track": body.track, **basis}
    try:
        if body.year > (await years.overview(session, tenant_id))["current"]:
            after["students"] = await draft.start(session, tenant_id, body.year, body.track, basis)
            summary = f"새 연도 초안 시작: {body.year} (재학·휴학 {after['students']}명)"
        else:
            await years.start(session, tenant_id, body.year, body.track)
            summary = f"지난 연도 입력 시작: {body.year}"
    except years.YearError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    session.add(AuditLog(
        tenant_id=tenant_id, actor_user_id=user.id, action="EVAL_YEAR_START", target_type="tenant",
        target_id=str(tenant_id), meta={"summary": summary, "before": None, "after": after}))
    await session.commit()  # get_db commits after the response is sent: the screen opens the year at once
    return await years.overview(session, tenant_id)


class CloseYear(BaseModel):
    acknowledged: list[str] = []  # keys of the 점검 warnings that were ticked


class ReopenYear(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


def _audit_year(session, user: User, year: int, action: str, summary: str, before, after) -> None:
    session.add(AuditLog(tenant_id=user.tenant_id, actor_user_id=user.id, action=action, target_type="eval_year",
                         target_id=str(year), meta={"summary": summary, "eval_year": year, "before": before,
                                                    "after": after}))


@router.get("/years/closings")
async def get_closings(session: AsyncSession = Depends(get_db), tenant_id=Depends(get_current_tenant_id)) -> list[dict]:
    return await closing.history(session, tenant_id)


@router.get("/years/closings/{closing_id}/copy")
async def download_closing(closing_id: uuid.UUID, session: AsyncSession = Depends(get_db),
                           user: User = Depends(require_tenant_admin)) -> Response:
    """The copy made at a 마감 (.json.gz). It holds students' personal data, so each download is audited."""
    c = await session.scalar(select(YearClosing).options(undefer(YearClosing.content)).where(
        YearClosing.id == closing_id, YearClosing.tenant_id == user.tenant_id))
    if c is None:
        raise HTTPException(status_code=404, detail="마감 보관본을 찾을 수 없습니다")
    _audit_year(session, user, c.eval_year, "EVAL_YEAR_COPY_DOWNLOAD",
                f"마감 보관본 내려받기: {c.eval_year} 평가연도 {c.round}차", None, {"sha256": c.sha256})
    return Response(c.content, media_type="application/gzip", headers={
        "Content-Disposition": f'attachment; filename="settleon-{c.eval_year}-closing-{c.round}.json.gz"'})


@router.get("/years/{year}/check")
async def check_year(year: int, session: AsyncSession = Depends(get_db),
                     tenant_id=Depends(get_current_tenant_id)) -> dict:
    try:
        return await closing.check(session, tenant_id, year)
    except years.YearError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/years/{year}/close")
async def close_year(year: int, body: CloseYear, session: AsyncSession = Depends(get_db),
                     user: User = Depends(require_tenant_admin)) -> dict:
    try:
        c = await closing.close(session, user.tenant_id, year, set(body.acknowledged), user)
    except years.YearError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    _audit_year(session, user, year, "EVAL_YEAR_CLOSE", f"{year} 평가연도 마감 ({c.round}차): {c.summary['label']}", None,
                {"round": c.round, "verdict": c.summary["verdict"], "warnings": c.summary["warnings"],
                 "sha256": c.sha256})
    await session.commit()  # get_db commits after the response is sent: the screen reloads at once
    return await years.overview(session, user.tenant_id)


@router.post("/years/{year}/reopen")
async def reopen_year(year: int, body: ReopenYear, session: AsyncSession = Depends(get_db),
                      user: User = Depends(require_tenant_admin)) -> dict:
    try:
        c = await closing.reopen(session, user.tenant_id, year, body.reason, user)
    except years.YearError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    _audit_year(session, user, year, "EVAL_YEAR_REOPEN", f"{year} 평가연도 마감 해제 ({c.round}차): {c.reopen_reason}",
                {"round": c.round, "closed": True}, {"closed": False, "reason": c.reopen_reason})
    await session.commit()
    return await years.overview(session, user.tenant_id)


@router.post("/years/{year}/promote")
async def promote_year(year: int, body: CloseYear, session: AsyncSession = Depends(get_db),
                       user: User = Depends(require_tenant_admin)) -> dict:
    try:
        found = await draft.promote(session, user.tenant_id, year, set(body.acknowledged))
    except years.YearError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    _audit_year(session, user, year, "EVAL_YEAR_PROMOTE", f"{year} 평가연도 초안을 진행 중으로 올림",
                {"state": "draft"}, {"state": "current", "warnings": [
                    {k: i[k] for k in ("key", "label", "count", "unit")} for i in found["items"] if i["count"]]})
    await session.commit()
    return await years.overview(session, user.tenant_id)


@router.delete("/years/{year}")
async def delete_draft(year: int, session: AsyncSession = Depends(get_db),
                       tenant_id=Depends(get_current_tenant_id), user: User = Depends(require_tenant_admin)) -> dict:
    try:
        deleted, backup = await draft.delete(session, tenant_id, year, user)
    except years.YearError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    _audit_year(session, user, year, "EVAL_YEAR_DRAFT_DELETE",
                f"{year} 평가연도 초안 삭제: {sum(deleted.values())}건 (백업 {backup.id})",
                {"rows": deleted}, {"backup_id": str(backup.id), "backup_sha256": backup.sha256})
    await session.commit()
    return await years.overview(session, tenant_id)


@router.get("/config", response_model=TenantConfig)
async def get_config(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> TenantConfig:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="tenant not found")
    return _to_config(tenant, await _student_count(session, tenant_id), await _capital_sidos(session, tenant))


@router.put("/config")
async def put_config(
    body: TenantConfigUpdate,
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
):
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="tenant not found")
    before = {f: _plain(getattr(tenant, f)) for f in AUDITED}
    if years.is_chosen(session):  # a past year is open: only its own settings can change
        if body.eval_year is not None and body.eval_year != tenant.eval_year:
            raise HTTPException(status_code=409, detail="현재 평가연도를 바꾸려면 먼저 화면의 평가연도를 현재 연도로 되돌리세요")
        if any(getattr(body, f) is not None and getattr(body, f) != before[f] for f in SHARED):
            raise HTTPException(status_code=409, detail="학교명·학교유형·본교/분교·소재지는 모든 연도에 함께 쓰입니다. "
                                                        "화면의 평가연도를 현재 연도로 되돌린 뒤 바꾸세요")
    year = body.eval_year if body.eval_year is not None else tenant.eval_year
    if _changes(body, before) and await years.is_closed(session, tenant_id, year):
        raise HTTPException(status_code=409, detail=years.closed_text(year))
    if body.eval_year is not None and body.eval_year != tenant.eval_year:
        if not (2024 <= body.eval_year <= 2100):
            raise HTTPException(status_code=422, detail="eval_year out of range")
        if not await has_rules(session, tenant, body.eval_year):
            raise HTTPException(status_code=422, detail=f"{body.eval_year} 평가연도의 판정 기준이 아직 없습니다")
        try:
            await years.refuse_skipping_the_draft(session, tenant, body.eval_year)
        except years.YearError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        await switch_year(session, tenant, body.eval_year)
        # the form sends every field: one the user did not change must not overwrite the other year's own value
        body = TenantConfigUpdate(**{f: getattr(body, f) for f in body.model_fields_set
                                     if f not in YEAR_SETTINGS or getattr(body, f) != before[f]})

    if body.school_type is not None:
        _validate("school_type", body.school_type, SCHOOL_TYPES)
        tenant.school_type = body.school_type
    if body.certification_status is not None:
        _validate("certification_status", body.certification_status, CERT_STATUSES)
        tenant.certification_status = body.certification_status
    if body.region is not None:
        _validate("region", body.region, REGIONS)
        tenant.region = body.region
    if body.name is not None:
        tenant.name = body.name
    if body.enrollment_count is not None:
        if body.enrollment_count < 0:
            raise HTTPException(status_code=422, detail="enrollment_count must be >= 0")
        tenant.enrollment_count = body.enrollment_count
    if body.domestic_avg_net_tuition is not None:
        if body.domestic_avg_net_tuition < 0:
            raise HTTPException(
                status_code=422, detail="domestic_avg_net_tuition must be >= 0"
            )
        tenant.domestic_avg_net_tuition = Decimal(str(body.domestic_avg_net_tuition))
    if body.new_student_count is not None:
        if body.new_student_count < 0:
            raise HTTPException(status_code=422, detail="new_student_count must be >= 0")
        tenant.new_student_count = body.new_student_count
    _apply_v23(tenant, body, await _capital_sidos(session, tenant))

    after = {f: _plain(getattr(tenant, f)) for f in AUDITED}
    changed = [f for f in AUDITED if before[f] != after[f]]
    if changed:
        session.add(AuditLog(
            tenant_id=tenant.id, actor_user_id=user.id, action="TENANT_CONFIG_UPDATE", target_type="tenant",
            target_id=str(tenant.id),
            meta={"summary": "대학 기준 설정 변경: " + ", ".join(changed),
                  "before": {f: before[f] for f in changed}, "after": {f: after[f] for f in changed}},
        ))
    await session.flush()

    # Baseline changed -> every indicator's verdict may change: recalculate v2.3 (the v2.2 recalc is retired,
    # decision #126; it wrote stale yearly rows and 재계산 audit entries no screen reads).
    return {
        "config": _to_config(tenant, await _student_count(session, tenant_id), await _capital_sidos(session, tenant)),
        "ieqas": await recalculate_quietly(session, tenant_id),
    }
