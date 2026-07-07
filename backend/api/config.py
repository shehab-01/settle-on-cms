"""App-level evaluation defaults.

DEFAULT_EVAL_YEAR is the fallback 평가연도; a tenant may override it via
tenants.eval_year (대학 기준 설정). Threshold rows resolve by
`effective_year <= eval_year`, so the year decides e.g. the LANGUAGE(NEW)
bar (2025→30%, 2026→40%) and the 미인증 언어 부실 bar (2025→10%, 2026→15%).
"""

from __future__ import annotations

DEFAULT_EVAL_YEAR = 2026


def eval_year_for(tenant) -> int:
    """The active 평가연도 for a tenant (None-safe)."""
    year = getattr(tenant, "eval_year", None)
    return int(year) if year else DEFAULT_EVAL_YEAR


async def tenant_eval_year(session, tenant_id) -> int:
    """The active 평가연도 for a tenant id (router helper)."""
    from models.foundation import Tenant  # local import: avoid import cycles

    tenant = await session.get(Tenant, tenant_id)
    return eval_year_for(tenant)
