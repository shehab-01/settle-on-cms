"""인증이력 and the 추이 charts read the v2.3 result for a year that has one; the 비자 summary counts 재적 only."""

from __future__ import annotations

from decimal import Decimal

import pytest

from api.services import ieqas_recalc
from ieqas.domain import Indicator
from models.domain import Student
from models.rule_engine import IndicatorResult
from tests.test_ieqas_recalc_db import make_school, rich_data, write
from tests.test_ieqas_screens_db import api

pytestmark = pytest.mark.db


def test_history_and_trends_use_the_v23_result(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        await write(session, tenant, rich_data())
        calc = await ieqas_recalc.recalculate(session, tenant)
        # a stale v2.2 yearly row for this year (the old visa upload still writes these) and an imported past year
        session.add(IndicatorResult(tenant_id=tenant.id, indicator_code="DROPOUT_RATE", eval_year=2026,
                                    calculated_value=Decimal("0"), passed=True))
        session.add(IndicatorResult(tenant_id=tenant.id, indicator_code="DROPOUT_RATE", eval_year=2025,
                                    calculated_value=Decimal("3.20"), passed=True))
        await session.flush()

        async with api(session, tenant) as client:
            trends = (await client.get("/indicators/trends")).json()
            years = (await client.get("/indicators/history/years")).json()

        after = calc.outcomes[Indicator.DROPOUT].after.ratio
        assert [(p["label"], p["value"]) for p in trends["DROPOUT_RATE"]] == [("2025", 3.2), ("2026", float(after))]
        assert "LANGUAGE_NEW" in trends and "LANGUAGE_ENROLLED" in trends

        assert [y["year"] for y in years] == ["2026", "2025"]
        now = years[0]
        assert now["title"].startswith("모니터링 · 핵심 ")
        assert now["title"].endswith(calc.verdict.label)
        assert f"중도탈락 {calc.verdict.items[0].after}%" in now["sub"]
        assert "언어 신입" in now["sub"] and "언어 재학" in now["sub"]
        assert (years[1]["badge_label"], years[1]["sub"]) == ("결과만 입력됨", "중도탈락률 3.2% 충족")  # as typed (WO-Y11)

    run_db(body)


def test_visa_summary_counts_enrolled_students_only(run_db) -> None:
    async def body(session):
        tenant = await make_school(session)
        for no, status in (("V1", "ENROLLED"), ("V2", "LEAVE"), ("V3", "GRADUATED"), ("V4", "WITHDRAWN")):
            session.add(Student(tenant_id=tenant.id, student_no=no, name=no, visa_type="D-2-2",
                                academic_status=status))
        await session.flush()
        async with api(session, tenant) as client:
            summary = (await client.get("/visa/summary")).json()
        assert summary["total"] == 2
        assert summary["by_type"] == [{"type": "D-2-2", "count": 2}]

    run_db(body)
