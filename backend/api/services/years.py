"""A school's 평가연도 (WO-U6, Y1–Y3; design WO-U8 stages 1 and 3).

``tenants.eval_year`` is the current year. ``models/years.py`` limits every query on the raw data to it; this module
changes it, together with the settings that belong to a year.

**Working on another year** (the 평가연도 selector): :func:`choose` makes one session work on another year of the
school, without touching the current one. The raw data follow through ``models/years.py``. The ``Tenant`` object of that
session shows the other year and its settings, so every service that reads ``tenant.track`` or ``tenant.eval_year`` works
unchanged; a changed setting is written to that year's ``tenant_years`` row, never to ``tenants``.

**A 초안** (WO-Y6–Y10; ``api/services/draft.py``) is the next year, prepared while the current one is still open. It is
worked on like any other year (:func:`choose`); :func:`on_draft` tells the places that must say so.

**A closed year** (WO-U7; ``api/services/closing.py`` closes and reopens it) is read-only: ``api/deps.py`` refuses a
request that would change it. It keeps the 판정 기준, the 학과 → 계열 map and the school's profile it was closed with
(:func:`frozen`), whatever happens to them later.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Numeric, event, func, inspect, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from api.timefmt import KST
from models import AuditLog, IndicatorResult, RuleConfig, Student, Tenant, TenantYear, YearClosing
from models.years import CHOSEN

# 신청 트랙, 기준일 and 규모: a school may answer these differently each year. Name, 학교 유형 and 소재지 are the school's.
YEAR_SETTINGS = (
    "track", "certification_status", "tuition_basis_option", "law_basis_option", "law_exclude_leavers",
    "new_teps_basis", "enrollment_count", "new_student_count", "domestic_avg_net_tuition", "enrolled_foreign_count",
    "total_foreign_count", "new_foreign_override_degree", "new_foreign_override_grad", "illegal_stay_count_official",
    "video30_rule_exists", "video30_rule_text",
)
# Numbers of one year: a past year starts without them, as this year's would give it a wrong result unnoticed.
YEAR_NUMBERS = (
    "new_student_count", "domestic_avg_net_tuition", "enrolled_foreign_count", "total_foreign_count",
    "new_foreign_override_degree", "new_foreign_override_grad", "illegal_stay_count_official", "video30_rule_exists",
    "video30_rule_text",
)
SCHOOL_PROFILE = ("name", "school_type", "campus", "sido", "region", "course_type")  # the school's own; a closed year keeps them
DRAFT = "draft"  # tenant_years.state
VIEW = "year_view"  # session.info key: the YearView of the year this session works on


class YearError(ValueError):
    """The 평가연도 cannot be used; the message is for the user."""


def _stored(value):
    return format(value, "f") if isinstance(value, Decimal) else value


def snapshot(tenant: Tenant) -> dict:
    return {f: _stored(getattr(tenant, f)) for f in YEAR_SETTINGS}


def _values(settings: dict) -> dict:
    columns = Tenant.__table__.c
    return {f: Decimal(settings[f]) if settings[f] is not None and isinstance(columns[f].type, Numeric) else settings[f]
            for f in YEAR_SETTINGS if f in settings}


def _restore(tenant: Tenant, settings: dict) -> None:
    for f, v in _values(settings).items():
        setattr(tenant, f, v)


async def switch_year(session: AsyncSession, tenant: Tenant, year: int) -> None:
    """Make ``year`` the current 평가연도: keep the settings of the year being left, bring back those of ``year``.
    A year the school has not used starts with the settings of the year being left. No data is copied or deleted."""
    if VIEW in session.info:
        raise YearError("현재 평가연도를 바꾸려면 먼저 화면의 평가연도를 현재 연도로 되돌리세요")
    if year == tenant.eval_year:
        return
    rows = {r.eval_year: r for r in await session.scalars(select(TenantYear).where(
        TenantYear.tenant_id == tenant.id, TenantYear.eval_year.in_((tenant.eval_year, year))))}
    left = rows.get(tenant.eval_year)
    if left is None:
        session.add(TenantYear(tenant_id=tenant.id, eval_year=tenant.eval_year, settings=snapshot(tenant)))
    else:
        left.settings = snapshot(tenant)
    if year in rows:
        _restore(tenant, rows[year].settings)
    tenant.eval_year = year
    await session.flush()


async def has_rules(session: AsyncSession, tenant: Tenant, year: int) -> bool:
    """A 평가연도 can be worked on only when its 판정 기준 are stored (seeds/rule_configs.py)."""
    return await session.scalar(select(RuleConfig.id).where(
        RuleConfig.year == year, RuleConfig.course_type == tenant.course_type,
        RuleConfig.tenant_id.is_(None)).limit(1)) is not None


# ───────────── closed years (WO-U7) ─────────────


def closed_text(year: int) -> str:
    return (f"{year} 평가연도는 마감되어 읽기 전용입니다. 고치려면 대학 기준 설정의 평가연도 관리에서 "
            "관리자가 마감을 해제해야 합니다")


async def hold(session: AsyncSession, tenant_id, *, alone: bool = False) -> None:
    """Until the end of the transaction: requests that write hold the school together, closing or reopening a year
    holds it ``alone``. So no upload can end up in a year after its copy was made."""
    lock = func.pg_advisory_xact_lock if alone else func.pg_advisory_xact_lock_shared
    await session.execute(select(lock(func.hashtextextended(f"eval_year:{tenant_id}", 0))))


def _closed(tenant_id, year: int) -> list:
    return [YearClosing.tenant_id == tenant_id, YearClosing.eval_year == year, YearClosing.reopened_at.is_(None)]


async def is_closed(session: AsyncSession, tenant_id, year: int) -> bool:
    return await session.scalar(select(YearClosing.id).where(*_closed(tenant_id, year))) is not None


async def ensure_open(session: AsyncSession, tenant_id, year: int) -> None:
    if await is_closed(session, tenant_id, year):
        raise YearError(closed_text(year))


async def frozen(session: AsyncSession, tenant: Tenant) -> dict | None:
    """What the year being worked on was closed with (school, settings, dept_map, rules); None while it is open."""
    return await session.scalar(select(YearClosing.frozen).where(*_closed(tenant.id, tenant.eval_year)))


# ───────────── working on another year (WO-Y1, Y3) ─────────────


@dataclass
class YearView:
    tenant_id: uuid.UUID
    year: int
    row: TenantYear
    settings: dict
    school: dict  # SCHOOL_PROFILE of a closed year; empty while it is open


def _show(tenant: Tenant, view: YearView | None) -> None:
    """Give the loaded school the chosen year's values, as if they had come from the database (nothing to save)."""
    if view is None or tenant.id != view.tenant_id:
        return
    for f, v in _values(view.settings).items():
        set_committed_value(tenant, f, v)
    for f, v in view.school.items():
        set_committed_value(tenant, f, v)
    set_committed_value(tenant, "eval_year", view.year)


@event.listens_for(Tenant, "load")
def _on_load(tenant, context) -> None:
    _show(tenant, context.session.info.get(VIEW))


@event.listens_for(Tenant, "refresh")
def _on_refresh(tenant, context, _attrs) -> None:
    _show(tenant, context.session.info.get(VIEW))


@event.listens_for(Session, "before_flush")
def _save_to_the_year(session, _context, _instances) -> None:
    """While another year is chosen, its settings go to its own row and the audit log names the year."""
    view = session.info.get(VIEW)
    if view is None:
        return
    for obj in list(session.dirty):
        if not isinstance(obj, Tenant) or obj.id != view.tenant_id:
            continue
        attrs = inspect(obj).attrs
        if attrs.eval_year.history.has_changes():
            raise YearError("다른 평가연도를 보는 중에는 현재 평가연도를 바꿀 수 없습니다")
        changed = {f: getattr(obj, f) for f in YEAR_SETTINGS if attrs[f].history.has_changes()}
        if changed:
            view.settings = {**view.settings, **{f: _stored(v) for f, v in changed.items()}}
            view.row.settings = view.settings
            for f, v in changed.items():
                set_committed_value(obj, f, v)
    for obj in session.new:
        if isinstance(obj, AuditLog) and obj.tenant_id == view.tenant_id and "eval_year" not in (obj.meta or {}):
            meta = dict(obj.meta or {})
            if meta.get("summary"):
                meta["summary"] = f"[{view.year}] {meta['summary']}"
            obj.meta = {**meta, "eval_year": view.year}


def is_chosen(session: AsyncSession) -> bool:
    """The session works on another year than the school's current one."""
    return VIEW in session.info


def on_draft(session: AsyncSession) -> bool:
    """The session works on the school's 초안 (never the current year), whose files must say so (WO-Y8)."""
    return VIEW in session.info and session.info[VIEW].row.state == DRAFT


async def leave(session: AsyncSession, tenant_id) -> None:
    """Back to the current year."""
    if VIEW not in session.info:
        return
    await session.flush()
    session.info.pop(VIEW), session.info.pop(CHOSEN)
    tenant = await session.get(Tenant, tenant_id)
    await session.refresh(tenant)


async def choose(session: AsyncSession, tenant_id, year: int) -> None:
    """Make this session work on ``year``; the school's current year stays as it is."""
    await leave(session, tenant_id)
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None or year == tenant.eval_year:
        return
    row = await session.scalar(select(TenantYear).where(TenantYear.tenant_id == tenant_id, TenantYear.eval_year == year))
    if row is None:
        raise YearError(f"{year} 평가연도는 아직 시작하지 않았습니다. 화면 위의 평가연도에서 다시 고르세요")
    await session.flush()
    kept = await session.scalar(select(YearClosing.frozen["school"]).where(*_closed(tenant_id, year)))
    view = YearView(tenant_id, year, row, dict(row.settings), kept or {})
    session.info[VIEW], session.info[CHOSEN] = view, year
    _show(tenant, view)


async def overview(session: AsyncSession, tenant_id) -> dict:
    """The years of the 평가연도 selector, newest first: the current one, the others the school has, and past years it
    could start (their 판정 기준 are stored). ``state``: current | draft | input | not_started; ``closed``: read-only.
    ``next``: the year 새 연도 시작 would make a 초안 of, and how many 재적생 it would take; None once it is there."""
    t = Tenant.__table__.c
    current, course, track = (await session.execute(
        select(t.eval_year, t.course_type, t.track).where(t.id == tenant_id))).one()
    years = {current: {"year": current, "state": "current", "track": track}}
    for row in await session.scalars(select(TenantYear).where(TenantYear.tenant_id == tenant_id)):
        years.setdefault(row.eval_year, {"year": row.eval_year, "state": row.state or "input",
                                          "track": row.settings.get("track")})
    for year in await session.scalars(select(RuleConfig.year).where(
            RuleConfig.tenant_id.is_(None), RuleConfig.course_type == course, RuleConfig.year < current).distinct()):
        years.setdefault(year, {"year": year, "state": "not_started", "track": None})
    closed = set(await session.scalars(select(YearClosing.eval_year).where(
        YearClosing.tenant_id == tenant_id, YearClosing.reopened_at.is_(None))))
    following = None
    if (year := await next_year(session, tenant_id)) is not None:
        following = {"year": year, "students": await session.scalar(
            select(func.count()).select_from(Student.__table__).where(*enrolled(tenant_id, current)))}
    return {"current": current, "next": following,
            "years": [{**years[y], "closed": y in closed} for y in sorted(years, reverse=True)]}


async def settings_by_year(session: AsyncSession, tenant_id) -> dict[int, dict]:
    """평가연도 → its YEAR_SETTINGS as stored, whatever year the session works on."""
    t = Tenant.__table__.c
    now = (await session.execute(select(t.eval_year, *(t[f] for f in YEAR_SETTINGS)).where(t.id == tenant_id))).one()
    out = {row.eval_year: row.settings for row in await session.scalars(
        select(TenantYear).where(TenantYear.tenant_id == tenant_id))}
    return {**out, now.eval_year: dict(now._mapping)}


def enrolled(tenant_id, year: int) -> list:
    """The 재적생 of a year, 재학 and 휴학 (개정 8, answer 4), for statements on the ``students`` table."""
    s = Student.__table__.c
    return [s.tenant_id == tenant_id, s.eval_year == year, s.academic_status.in_(("ENROLLED", "LEAVE"))]


async def next_year(session: AsyncSession, tenant_id) -> int | None:
    """The year the school could start as a 초안: the one after the current, while there is no 초안."""
    t = Tenant.__table__.c
    year = 1 + await session.scalar(select(t.eval_year).where(t.id == tenant_id))
    taken = await session.scalar(select(TenantYear.id).where(
        TenantYear.tenant_id == tenant_id, or_(TenantYear.eval_year == year, TenantYear.state == DRAFT)).limit(1))
    return year if taken is None else None


def today() -> date:
    return datetime.now(KST).date()


async def year_to_start(session: AsyncSession, tenant_id) -> int | None:
    """The new year has begun and the school has no 평가연도 for it yet: only a reminder, nothing is made (WO-Y6)."""
    year = await next_year(session, tenant_id)
    return year if year is not None and today() >= date(year, 1, 1) else None


async def refuse_skipping_the_draft(session: AsyncSession, tenant: Tenant, year: int) -> None:
    """A later 평가연도 becomes the current one through its 초안 (WO-Y7), not by typing the year. A school without a
    single student may still set the year it begins with."""
    if year <= tenant.eval_year:
        return
    row = await session.scalar(select(TenantYear).where(TenantYear.tenant_id == tenant.id, TenantYear.eval_year == year))
    if row is not None and row.state == DRAFT:
        raise YearError(f"{year} 평가연도는 초안입니다. 초안을 열어 '진행 중으로 올리기'를 쓰세요")
    if row is None and await session.scalar(select(Student.id).where(Student.tenant_id == tenant.id).limit(1)):
        raise YearError("새 평가연도는 평가연도 관리의 '새 연도 시작'으로 만드세요")


async def start(session: AsyncSession, tenant_id, year: int, track: str) -> TenantYear:
    """Start entering a past year (WO-Y3). It takes the school's basis options, but none of this year's numbers."""
    await leave(session, tenant_id)
    offered = {y["year"]: y["state"] for y in (await overview(session, tenant_id))["years"]}
    if offered.get(year) != "not_started":
        raise YearError(f"{year} 평가연도는 새로 시작할 수 없습니다" if year not in offered else
                        f"{year} 평가연도는 이미 있습니다")
    tenant = await session.get(Tenant, tenant_id)
    settings = {**snapshot(tenant), **dict.fromkeys(YEAR_NUMBERS), "track": track,
                "certification_status": certification_for(track)}
    row = TenantYear(tenant_id=tenant_id, eval_year=year, settings=settings)
    session.add(row)
    await session.flush()
    return row


def certification_for(track: str) -> str:
    """The old 인증상태 the pre-v2.3 pages read, kept in step with the track."""
    return "CERTIFIED" if track == "monitoring" else "NOT_CERTIFIED"


async def not_in_history(session: AsyncSession, tenant: Tenant) -> set[int]:
    """Calculated years the history lists leave out: those without a single student (only opened, or left again) and the
    초안. The year being worked on is never one of them."""
    s, r = Student.__table__.c, IndicatorResult.__table__.c
    calculated = set(await session.scalars(select(r.eval_year).where(r.tenant_id == tenant.id, r.stage.is_not(None))
                                           .distinct()))
    filled = set(await session.scalars(select(s.eval_year).where(s.tenant_id == tenant.id).distinct()))
    drafts = set(await session.scalars(select(TenantYear.eval_year).where(
        TenantYear.tenant_id == tenant.id, TenantYear.state == DRAFT)))
    return (calculated - filled | drafts) - {tenant.eval_year}


def on_roster(model):
    """Condition: the record's student is on the current year's roster. 비자, 비자 변경 and 상담 records are kept by
    학번, not by year, so they can outlive the roster row."""
    return select(Student.id).where(Student.tenant_id == model.tenant_id,
                                    Student.student_no == model.student_no).exists()
