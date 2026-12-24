"""WO-V11: which 등록금 산출 제외 reasons a 소명 can waive is a rule (TUITION_CLAIM_WAIVES), not code. WO-V6: the
accepted English scores shown on the language screens come from the rules too."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from ieqas.calc import tuition
from ieqas.calc.language import english_scores
from ieqas.calc.tuition import TuitionRecordIn, classify_records
from tests.builders import ctx, roster, student

GOOD_DAY, LATE = date(2025, 9, 1), date(2025, 12, 1)
STUDENTS = roster(student("s1"), student("left", enrollment_status="자퇴", status_changed_on=date(2025, 11, 1)),
                  student("back", enrollment_status="재학", status_changed_on=date(2025, 9, 1)))
CASES = {
    tuition.WAIVE_REFUND: dict(refunded=True),
    tuition.WAIVE_LEAVE: dict(student_no="left"),
    tuition.WAIVE_PARTIAL: dict(payment_method="일부"),
    tuition.WAIVE_SPLIT: dict(payment_method="분할", paid_date=LATE),
    tuition.WAIVE_NO_DATE: dict(paid_date=None),
    tuition.WAIVE_LATE: dict(paid_date=LATE),
    tuition.WAIVE_EARLY_RETURN: dict(student_no="back", paid_date=date(2025, 5, 1)),
}


def with_waives(names) -> object:
    c = ctx("monitoring", "univ4")
    rules = [replace(r, value_text=",".join(names)) if r.indicator == "TUITION_CLAIM_WAIVES" else r
             for r in c.rules.rules]
    return replace(c, rules=replace(c.rules, rules=rules, _cache={}))


def classify(c, **kw):
    base = dict(row_no=1, student_no="s1", semester="2025-2", billed_amount=4_000_000, paid_date=GOOD_DAY,
                refunded=False, is_claim=True, claim_evidence=True)
    return classify_records([TuitionRecordIn(**{**base, **kw})], STUDENTS, c)[0]


def test_the_seed_rule_keeps_every_reason() -> None:
    names = ctx("monitoring", "univ4").rules.items("TUITION_CLAIM_WAIVES")
    assert set(names) == set(tuition.WAIVABLE) == set(CASES) and len(names) == len(CASES)


@pytest.mark.parametrize("name", CASES)
def test_a_reason_taken_out_of_the_rule_is_not_waived(name) -> None:
    kept = classify(ctx("monitoring", "univ4"), **CASES[name])
    assert (kept.included_before, kept.included_after) == (False, True)

    row = classify(with_waives([n for n in tuition.WAIVABLE if n != name]), **CASES[name])
    assert (row.included_before, row.included_after) == (False, False)
    assert row.reasons[-1].startswith("소명자: 소명으로 인정하지 않는 사유 (")


def test_the_old_combined_column_needs_both_reasons() -> None:
    assert classify(ctx("monitoring", "univ4"), refunded_or_leave=True).included_after
    for name in (tuition.WAIVE_REFUND, tuition.WAIVE_LEAVE):
        assert not classify(with_waives([n for n in tuition.WAIVABLE if n != name]), refunded_or_leave=True).included_after


def test_a_row_that_cannot_be_waived_does_not_ask_for_missing_items() -> None:
    assert classify(ctx("monitoring", "univ4"), paid_date=LATE, refunded=None).missing == ["refunded"]
    assert classify(with_waives([]), paid_date=LATE, refunded=None).missing == []


def test_english_scores_table() -> None:
    rows = {(r["test"], r["period"]): r["minimum"] for r in english_scores(ctx("monitoring", "univ4"))}
    assert rows[("TOEFL (PBT)", "")] == "530점 이상"
    assert rows[("TOEFL (iBT)", "응시일 2026-01-20까지")] == "59점 이상"
    assert rows[("TOEFL (iBT)", "응시일 2026-01-21부터")] == "3.5점 이상"
    assert rows[("CEFR", "")] == "B2등급 이상"
    assert len(rows) == 8  # seven tests, iBT twice
