"""평가연도 of the raw data (WO-U6, design WO-U8 stage 1).

A model with :class:`YearScoped` keeps one set of rows per school and 평가연도. This module is the one place that
applies the year, so no query can forget it:

- every ORM select, update and delete on such a model sees only the school's current 평가연도;
- a new object gets that year on flush.

What it does not cover: Core statements on ``Model.__table__`` / ``Base.metadata.tables``, and ``insert()`` statements.
Those name ``eval_year`` themselves; an insert without it fails (the column is NOT NULL, without a default).

``execution_options(all_years=True)`` reads every year.

A request may work on another year than the school's current one (WO-Y1, Y3): ``session.info[CHOSEN]`` names it, and
the filter uses that year instead. ``api/services/years.py`` sets it.
"""

from __future__ import annotations

import uuid

from sqlalchemy import Integer, event, select
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, Session, mapped_column, with_loader_criteria

from models.foundation import Tenant


CHOSEN = "eval_year"  # session.info key: the 평가연도 this request works on, when it is not the current one


class YearScoped:
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)  # each model adds its foreign key
    eval_year: Mapped[int] = mapped_column(Integer, nullable=False)


def _current_year(cls):
    tenant = Tenant.__table__.alias("year_tenant")
    return cls.eval_year == select(tenant.c.eval_year).where(tenant.c.id == cls.tenant_id).scalar_subquery()


@event.listens_for(Session, "do_orm_execute")
def _only_current_year(state) -> None:
    if not (state.is_select or state.is_update or state.is_delete) or state.is_column_load:
        return
    if state.execution_options.get("all_years"):
        return
    year = state.session.info.get(CHOSEN)
    criteria = _current_year if year is None else lambda cls: cls.eval_year == year
    state.statement = state.statement.options(with_loader_criteria(YearScoped, criteria, include_aliases=True))


@event.listens_for(Session, "before_flush")
def _stamp_current_year(session, _context, _instances) -> None:
    for row in session.new:
        if isinstance(row, YearScoped) and row.eval_year is None:
            row.eval_year = session.get(Tenant, row.tenant_id).eval_year
