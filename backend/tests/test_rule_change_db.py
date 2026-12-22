"""WO §9 완료 기준: once a 미확정 item is confirmed, replacing its setting is enough — U-01 needs one rule row.

U-01: NEW TEPS 326 (신청서식) vs 202 (신구대조표). If the 재단 confirmed another number, the single national row
``LANG_EN_SCORE.*.*.NEW_TEPS.form_326`` is updated and the next calculation uses it; no code changes.
Run with IEQAS_TEST_DATABASE_URL set; rolled back.
"""

from __future__ import annotations

import dataclasses
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import update

from api.services.ieqas_recalc import compute
from ieqas.calc.language import LanguageScoreIn
from ieqas.domain import EntryTrack
from models import RuleConfig
from tests import ieqas_sample as sample
from tests.test_ieqas_recalc_db import make_school, write

pytestmark = pytest.mark.db


def _english(cells: dict) -> int:
    return cells.get("n3", 0) + cells.get("n4", 0)


def test_replacing_one_rule_row_changes_the_result(run_db) -> None:
    async def body(session):
        data = sample.sample_data()
        data.students["S01"] = dataclasses.replace(data.students["S01"], entry_track=EntryTrack.ENGLISH)
        data.scores = [s for s in data.scores if s.student_no != "S01"]
        data.scores.append(LanguageScoreIn(99, "S01", "NEW_TEPS", Decimal(300), None, date(2025, 12, 1)))
        tenant = await make_school(session)  # new_teps_basis = form_326 (the default)
        await write(session, tenant, data)

        before = (await compute(session, tenant)).outcomes["lang_new"].before
        assert _english(before.cells) == 0  # 300 < 326

        result = await session.execute(
            update(RuleConfig)
            .where(RuleConfig.tenant_id.is_(None), RuleConfig.year == 2026,
                   RuleConfig.rule_key == "LANG_EN_SCORE.*.*.NEW_TEPS.form_326")
            .values(value=300, status="확정"))
        assert result.rowcount == 1

        after = (await compute(session, tenant)).outcomes["lang_new"].before
        assert _english(after.cells) == 1
        assert after.ratio > before.ratio

    run_db(body)
