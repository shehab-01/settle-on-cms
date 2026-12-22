"""The pure pipeline (ieqas.pipeline): every indicator + verdict for one school, and its JSON."""

import json

from ieqas.domain import Indicator, Judgment
from ieqas.pipeline import ORDER, TenantData, calculate, outcome_body, stage_dict
from tests import ieqas_sample as sample


def test_sample_school_matches_nrf() -> None:
    calc = calculate(sample.sample_data(), sample.sample_ctx())
    stages = {(str(k), s): getattr(o, s) for k, o in calc.outcomes.items() if o is not None for s in ("before", "after")}

    assert calc.outcomes[Indicator.VIDEO30] is None  # 단순동영상 is a 실태조사 indicator
    assert {k for k, _ in stages} == {"tuition", "law_edu", "lang_new", "lang_enrolled", "dropout", "illegal_stay"}
    for key, ratio in sample.EXPECTED.items():
        assert stages[key].ratio == ratio, key
    assert stages[("tuition", "before")].cells == sample.EXPECTED_TUITION_CELLS
    assert stages[("tuition", "before")].judgment == Judgment.MET
    assert stages[("dropout", "after")].judgment == Judgment.MET
    assert stages[("illegal_stay", "after")].detail["source"] == "official"
    assert calc.verdict.verdict == "pass"
    assert calc.verdict.counts == sample.EXPECTED_COUNTS


def test_empty_survey_school_is_incomplete() -> None:
    calc = calculate(TenantData(), sample.ctx("survey"))
    assert calc.outcomes[Indicator.DROPOUT] is None
    assert calc.outcomes[Indicator.VIDEO30].after.status == "missing_input"
    assert calc.verdict.verdict == "incomplete"


def test_results_are_json() -> None:
    for track in ("new", "monitoring", "survey"):
        calc = calculate(sample.sample_data(), sample.sample_ctx(track))
        json.dumps(calc.verdict.as_detail(), default=str)
        for key, outcome in calc.outcomes.items():
            if outcome is None:
                continue
            json.dumps(outcome_body(key, outcome))  # no Decimal/date left after jsonable
            json.dumps(stage_dict(outcome.after))


def test_order_lists_every_indicator_once() -> None:
    assert sorted(ORDER) == sorted(Indicator)
