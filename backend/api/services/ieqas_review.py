"""대학 검토 값 (X-05, WO-20): the value the school's reviewer writes next to SettleOn's value.

Each indicator screen shows, per stage, 재단 양식 값 (calculated) · 대학 검토 값 (typed) · TRUE 여부.
``match`` compares both at the form's two decimals (ROUND_HALF_UP, as the core rounds ratios);
it is None while either side is missing.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import eval_year_for
from ieqas.core.decimal_utils import round_half_up
from models import AuditLog, ReviewValue, Tenant

INDICATORS = ("illegal_stay", "dropout", "tuition", "law_edu", "lang_new", "lang_enrolled")
STAGES = ("before", "after")
LIMIT = Decimal("9999999.99")  # NUMERIC(9, 2)


async def load(session: AsyncSession, tenant: Tenant, indicator: str | None = None) -> dict[tuple[str, str], ReviewValue]:
    stmt = select(ReviewValue).where(ReviewValue.tenant_id == tenant.id,
                                     ReviewValue.course_type == tenant.course_type,
                                     ReviewValue.eval_year == eval_year_for(tenant))
    if indicator is not None:
        stmt = stmt.where(ReviewValue.indicator == indicator)
    return {(r.indicator, r.stage): r for r in (await session.scalars(stmt)).all()}


def body(review: ReviewValue | None, ratio) -> dict | None:
    """The ``review`` member of one stage; ``ratio`` is the calculated value (Decimal, or its text)."""
    if review is None:
        return None
    match = None
    if ratio is not None:
        match = round_half_up(Decimal(str(ratio))) == review.value
    return {"value": format(review.value, "f"), "match": match, "source": review.source, "note": review.note,
            "updated_at": review.updated_at}


def parse_value(raw) -> Decimal | None:
    """Two decimals, as the form shows them; None clears the value. Raises ValueError."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    if isinstance(raw, bool):
        raise ValueError("숫자를 입력하세요")
    try:
        value = Decimal(str(raw).strip().rstrip("%").replace(",", ""))
    except InvalidOperation:
        raise ValueError(f"숫자가 아닙니다: {raw}") from None
    if not value.is_finite() or abs(value) > LIMIT:
        raise ValueError(f"입력할 수 없는 값입니다: {raw}")
    if value != round_half_up(value):
        raise ValueError("소수점 둘째 자리까지 입력하세요 (서식과 같은 자리수)")
    return round_half_up(value)


async def put(session: AsyncSession, tenant: Tenant, indicator: str, stage: str, raw, note: str | None = None,
              user=None, source: str = "manual") -> ReviewValue | None:
    """Store (or, with an empty value, clear) one review value."""
    value = parse_value(raw)
    year = eval_year_for(tenant)
    note = (note or "").strip() or None
    current = (await load(session, tenant, indicator)).get((indicator, stage))
    before = None if current is None else format(current.value, "f")
    before_note = None if current is None else current.note
    if value is None:
        if current is not None:
            await session.execute(delete(ReviewValue).where(ReviewValue.id == current.id))
        row = None
    else:
        row = current or ReviewValue(tenant_id=tenant.id, course_type=tenant.course_type, eval_year=year,
                                     indicator=indicator, stage=stage)
        row.value, row.note, row.source = value, note, source
        row.updated_by = getattr(user, "id", None)
        session.add(row)
    after = None if value is None else format(value, "f")
    if before != after or (row is not None and before_note != note):
        session.add(AuditLog(
            tenant_id=tenant.id, actor_user_id=getattr(user, "id", None), action="IEQAS_REVIEW_VALUE",
            target_type="ieqas_review_values", target_id=f"{indicator}:{stage}",
            meta={"summary": f"대학 검토 값: {indicator} {stage} {before or '-'} → {after or '-'}",
                  "before": {"value": before}, "after": {"value": after, "note": note}},
        ))
    await session.flush()
    if row is not None:
        await session.refresh(row)
    return row
