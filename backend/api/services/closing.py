"""점검, 마감 and 마감 해제 of a 평가연도 (WO-R2, U7, Y3, Y4; year management stage 4).

:func:`check` counts what still has to be settled. ``required`` items must be 0 (소명 사유 미입력, 소명 증빙 없음, 공시
불일치 without a 사유); ``warning`` items (no 공시값, 확정 불가 지표, 수료일 없음, 정성 미완) only have to be seen and ticked (the CEO's answer 7).
진행 중 승격 (WO-Y9, ``api/services/draft.py``) uses the same check, and also needs the 공시값 and the year before closed;
the final report (WO-21~) will use it too.

:func:`close` keeps a copy of the year's data, results and rules as the next 마감 차수, and the year is read-only from then
on: ``api/deps.py`` refuses its changes, and it is calculated with the rules it was closed with (``years.frozen``).
:func:`reopen` needs a reason. The copies of earlier 차수 are never changed or deleted (the CEO's answer 5).
"""

from __future__ import annotations

import gzip
import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from api.services import ieqas_inputs, qualitative, tenant_reset, years
from api.services.ieqas_recalc import compute, load_dept_map, load_ruleset, recalculate
from api.services.years import SCHOOL_PROFILE, YearError
from ieqas.calc.language import completion_unknown
from ieqas.calc.verdict import LABELS
from ieqas.domain import Indicator, ResultStatus
from ieqas.pipeline import Calculation
from ieqas.rules.loader import rule_values
from models import (
    ClaimEvidenceFile,
    DisclosureEvidenceFile,
    QualitativeFile,
    QualitativeImage,
    Student,
    Tenant,
    User,
    YearClosing,
    YearClosingFile,
)

REQUIRED, WARNING = "required", "warning"
FORMAT = "settleon-year-closing/1"
# every table of the year; what an undo would put back is no data of the year
TABLES = tuple(n for n in (*tenant_reset.RESET_TABLES, *tenant_reset.WRITTEN_TABLES)
               if "eval_year" in tenant_reset._table(n).c and n != "upload_undos")
CLAIMS, DISCLOSURES = "/dashboard/claims", "/dashboard/disclosures"


@dataclass
class Item:
    key: str
    level: str
    label: str
    unit: str
    href: str
    parts: list[dict] = field(default_factory=list)  # {label, count, href}

    @property
    def count(self) -> int:
        return sum(p["count"] for p in self.parts)

    def add(self, label: str, count: int, href: str | None = None) -> None:
        if count:
            self.parts.append({"label": label, "count": count, "href": href or self.href})

    def body(self) -> dict:
        return {"key": self.key, "level": self.level, "label": self.label, "unit": self.unit, "count": self.count,
                "href": self.parts[0]["href"] if len(self.parts) == 1 else self.href, "parts": self.parts}


async def _on(session: AsyncSession, tenant_id, year: int) -> Tenant:
    """The school, with the session working on ``year``."""
    await years.choose(session, tenant_id, year)
    return await session.get(Tenant, tenant_id)


async def items_for(session: AsyncSession, tenant: Tenant, calc: Calculation) -> list[Item]:
    reason = Item("claim_reason", REQUIRED, "소명 사유 미입력", "건", CLAIMS)
    evidence = Item("claim_evidence", REQUIRED, "소명 증빙 없음", "명", CLAIMS)
    mismatch = Item("disclosure_reason", REQUIRED, "공시 불일치 사유 없음", "건", DISCLOSURES)
    # a 초안 is promoted only after the 공시자료 have been compared (WO-Y9); a 마감 without them is possible
    no_value = Item("disclosure_missing", REQUIRED if years.on_draft(session) else WARNING, "공시값 없음", "건", DISCLOSURES)
    open_ = Item("undetermined", WARNING, "확정 불가 지표", "개", "/dashboard/supplement")
    completed = Item("completion_date", WARNING, "수료일 없음", "건", f"{CLAIMS}?indicator={Indicator.LANG_NEW}")
    for key, outcome in calc.outcomes.items():
        if outcome is None:  # the track has no such indicator
            continue
        label, link = LABELS.get(key, str(key)), f"{CLAIMS}?indicator={key}"
        rows = {Indicator.TUITION: "rows", Indicator.LAW_EDU: "attendance"}.get(key)
        if rows:
            reason.add(label, sum(1 for r in getattr(outcome, rows) if r.is_claim and r.claim_reason is None), link)
        if key == Indicator.LANG_NEW:
            completed.add(label, completion_unknown(outcome.rows))
        evidence.add(label, (outcome.after.detail.get("claims") or {}).get("no_evidence", 0), link)
        if outcome.after.judgment is None and outcome.after.status != ResultStatus.EXCLUDED:
            open_.add(label, 1)
    for key, entry in (await ieqas_inputs.compare(session, tenant)).items():
        label = LABELS.get(key, key)
        mismatch.add(label, int(entry["status"] == "mismatch" and not entry.get("reason")))
        no_value.add(label, int(entry["status"] == "missing"))
    # the 신규인증 report prints them; one made without is never 제출용, and a closed year takes no more text
    texts = Item("qualitative", WARNING, "정성 미완", "개", "/dashboard/qualitative")
    if tenant.track == "new" and not years.on_draft(session):
        texts.add("정성 실적 자료", await qualitative.unfinished(session, tenant))
    return [reason, evidence, mismatch, no_value, open_, completed, texts]


async def check(session: AsyncSession, tenant_id, year: int) -> dict:
    """점검: what stands between the year and its 마감."""
    tenant = await _on(session, tenant_id, year)
    return await check_of(session, tenant, await compute(session, tenant))


async def check_of(session: AsyncSession, tenant: Tenant, calc: Calculation) -> dict:
    items = [i.body() for i in await items_for(session, tenant, calc)]
    students = await session.scalar(select(func.count()).select_from(Student).where(Student.tenant_id == tenant.id))
    if not students:
        items.insert(0, {"key": "roster", "level": REQUIRED, "label": "학생 명단 없음", "unit": "건", "count": 1,
                         "href": "/dashboard/upload", "parts": []})
    draft = years.on_draft(session)
    if draft:
        open_ = not await years.is_closed(session, tenant.id, tenant.eval_year - 1)
        items.append({"key": "previous_open", "level": REQUIRED, "label": f"{tenant.eval_year - 1} 평가연도 마감 안 함",
                      "unit": "건", "count": int(open_), "href": "/dashboard/settings", "parts": []})
    return {"year": tenant.eval_year, "draft": draft, "ready": not any(i["count"] for i in items if i["level"] == REQUIRED),
            "items": items}


def ensure_passed(found: dict, acknowledged: set[str], action: str) -> list[dict]:
    """Refuse the ``action`` unless every required item is at 0 and every open warning was ticked. Returns what is
    still open."""
    def text(items) -> str:
        return ", ".join(f"{i['label']} {i['count']}{i['unit']}" for i in items)

    left = [i for i in found["items"] if i["count"]]
    if not found["ready"]:
        raise YearError(f"먼저 해결해야 {action} 수 있습니다: " + text(i for i in left if i["level"] == REQUIRED))
    if unseen := [i for i in left if i["key"] not in acknowledged]:
        raise YearError("확인 체크가 필요합니다: " + text(unseen))
    return left


async def close(session: AsyncSession, tenant_id, year: int, acknowledged: set[str], user=None) -> YearClosing:
    """마감: check again, calculate once more, keep the copy. The caller holds the school alone (``years.hold``)."""
    tenant = await _on(session, tenant_id, year)
    if await years.is_closed(session, tenant_id, year):
        raise YearError(f"{year} 평가연도는 이미 마감되었습니다")
    if years.on_draft(session):
        raise YearError(f"{year} 평가연도는 초안입니다. 진행 중으로 올린 뒤에 마감할 수 있습니다")
    calc = await recalculate(session, tenant)
    left = ensure_passed(await check_of(session, tenant, calc), acknowledged, "마감할")

    rules = await load_ruleset(session, tenant)
    kept = {"school": {f: getattr(tenant, f) for f in SCHOOL_PROFILE}, "settings": years.snapshot(tenant),
            "dept_map": await load_dept_map(session, tenant), "rules": [rule_values(r) for r in rules.rules]}
    tables = await tenant_reset.dump(session, tenant, TABLES, without=("content",))
    number = 1 + (await session.scalar(select(func.max(YearClosing.round)).where(
        YearClosing.tenant_id == tenant_id, YearClosing.eval_year == year)) or 0)
    summary = {
        "track": tenant.track, "verdict": calc.verdict.verdict, "label": calc.verdict.label,
        "values": [{"indicator": str(k), "label": LABELS.get(k, str(k)),
                    "before": None if o.before.ratio is None else str(o.before.ratio),
                    "after": None if o.after.ratio is None else str(o.after.ratio),
                    "judgment": None if o.after.judgment is None else str(o.after.judgment)}
                   for k, o in calc.outcomes.items() if o is not None],
        "warnings": [{"key": i["key"], "label": i["label"], "count": i["count"], "unit": i["unit"]} for i in left],
        "rows": {k: len(v) for k, v in tables.items()},
    }
    now = datetime.now(timezone.utc)
    content = gzip.compress(json.dumps(
        {"format": FORMAT, "tenant": {"id": str(tenant_id), "slug": tenant.slug, "name": tenant.name},
         "eval_year": year, "round": number, "closed_at": now.isoformat(), "summary": summary, "frozen": kept,
         "tables": tables}, ensure_ascii=False).encode("utf-8"), compresslevel=6)
    closing = YearClosing(tenant_id=tenant_id, eval_year=year, round=number, summary=summary, frozen=kept,
                          content=content, size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest(),
                          closed_at=now, closed_by=getattr(user, "id", None))
    session.add(closing)
    await session.flush()
    # copied inside the database: they can be large
    for model in (ClaimEvidenceFile, DisclosureEvidenceFile, QualitativeFile, QualitativeImage):
        f = model.__table__.c
        await session.execute(pg_insert(YearClosingFile).from_select(
            ["tenant_id", "sha256", "content"],
            select(f.tenant_id, f.sha256, f.content).where(f.tenant_id == tenant_id, f.eval_year == year),
        ).on_conflict_do_nothing())
    return closing


async def reopen(session: AsyncSession, tenant_id, year: int, reason: str, user=None) -> YearClosing:
    """마감 해제: the year can be changed again; its copy stays."""
    reason = reason.strip()
    if not reason:
        raise YearError("마감 해제 사유를 적으세요")
    closing = await session.scalar(select(YearClosing).where(
        YearClosing.tenant_id == tenant_id, YearClosing.eval_year == year, YearClosing.reopened_at.is_(None)))
    if closing is None:
        raise YearError(f"{year} 평가연도는 마감되지 않았습니다")
    closing.reopened_at, closing.reopen_reason = datetime.now(timezone.utc), reason
    closing.reopened_by = getattr(user, "id", None)
    await session.flush()
    return closing


async def history(session: AsyncSession, tenant_id) -> list[dict]:
    """Every 마감 차수 of the school, newest first."""
    closer, opener = aliased(User), aliased(User)
    rows = await session.execute(
        select(YearClosing, closer.name, opener.name)
        .outerjoin(closer, closer.id == YearClosing.closed_by).outerjoin(opener, opener.id == YearClosing.reopened_by)
        .where(YearClosing.tenant_id == tenant_id)
        .order_by(YearClosing.eval_year.desc(), YearClosing.round.desc()))
    return [{"id": str(c.id), "year": c.eval_year, "round": c.round, "closed_at": c.closed_at, "closed_by": by,
             "reopened_at": c.reopened_at, "reopened_by": again, "reopen_reason": c.reopen_reason,
             "track": c.summary["track"], "label": c.summary["label"], "values": c.summary["values"],
             "warnings": c.summary["warnings"], "size_bytes": c.size_bytes} for c, by, again in rows]
