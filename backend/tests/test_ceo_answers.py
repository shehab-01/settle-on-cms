"""The CEO's answers of 2026-12-24 in the pure core (decision #135): 복학일 as an item that holds nothing back, the 불법체류율 alternate per track, and the 어학연수 수료일 of 신입 소명 ⑤."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from ieqas.calc.illegal_stay import compute_illegal_stay
from ieqas.calc.language import LangClaimIn, completion_window, compute_lang_new
from ieqas.calc.tuition import TuitionRecordIn, classify_records
from tests.builders import ctx, roster, student


def pay(method="완납", paid=date(2025, 8, 25), **kw):
    return TuitionRecordIn(1, "a", "2025-2", 4_000_000, paid, method, refunded=kw.pop("refunded", False), **kw)


def row(rec, **student_kw):
    return classify_records([rec], roster(student("a", **student_kw)), ctx())[0]


def test_blank_payment_method_counts_as_paid_in_full_but_is_missing() -> None:
    """Revision 9 (2026-12-28): the value is the same, the judgment waits."""
    blank, full = row(pay(None)), row(pay())
    assert blank.included_before and blank.missing == ["payment_method"] and not blank.optional
    assert replace(blank, missing=[]) == full and full.missing == []
    assert row(pay(None, refunded=True)).missing == []  # out anyway


@pytest.mark.parametrize(("confirmed", "settled", "counted", "missing"), [
    (True, True, 1_000_000, []),
    (None, True, 0, ["scholarship_confirmed"]),
    (True, None, 0, ["scholarship_settled"]),
    (None, None, 0, ["scholarship_confirmed", "scholarship_settled"]),
    (False, True, 0, []),
])
def test_a_scholarship_counts_only_when_both_marks_are_there(confirmed, settled, counted, missing) -> None:
    r = row(pay(scholarship_amount=1_000_000, scholarship_type="교내", scholarship_paid_date=date(2025, 9, 1),
                scholarship_confirmed=confirmed, scholarship_settled=settled))
    assert r.included_before and (r.counted_scholarship, r.missing) == (counted, missing)
    assert any("잠정" in w for w in r.warnings) == bool(missing)


def test_return_date_is_asked_only_for_an_early_payment() -> None:
    early = date(2025, 5, 20)
    assert row(pay(paid=early)).optional == ["returned_on"] and row(pay(paid=early)).included_before
    fallback = row(pay(paid=early), status_changed_on=date(2025, 9, 1))  # 학적변동일 read as 복학일: out, still asked
    assert not fallback.included_before and fallback.optional == ["returned_on"]
    assert row(pay(paid=early, returned_on=date(2025, 9, 1))).optional == []
    assert row(pay()).optional == [] and row(pay(paid=early, refunded=True)).optional == []


def illegal(track, value=None):
    c = ctx(track, "univ4", enrolled_foreign_count=500, illegal_stay_count_official=10)  # 2%: over 2% 미만, under 3%
    if value:
        c = replace(c, rules=replace(c.rules, _cache={}, rules=[
            replace(r, value_text=value) if r.indicator == "ILLEGAL_STAY_ALT" else r for r in c.rules.rules]))
    return compute_illegal_stay([], roster(student("a")), c, dropout_passed=True).before


@pytest.mark.parametrize(("track", "value", "judgment", "rule"), [
    ("monitoring", None, "met", "alt"), ("new", None, "not_met", "primary"),
    ("new", "Y", "met", "alt"), ("monitoring", "N", "not_met", "primary"),
])
def test_alternative_illegal_rate_is_a_setting_per_track(track, value, judgment, rule) -> None:
    v = illegal(track, value)
    assert (v.judgment, v.detail["rule"]) == (judgment, rule)


def fresh(no, admitted=date(2026, 3, 2)):
    return student(no, admission_term="2026-1", admission_date=admitted)


@pytest.mark.parametrize(("completed", "status", "check"), [
    (date(2024, 3, 2), "counted", "met"), (date(2024, 3, 1), "completion_out", "not_met"),
    (date(2026, 3, 2), "counted", "met"), (date(2026, 3, 3), "completion_out", "not_met"),
    (None, "counted", "unknown"),
])
def test_language_program_must_end_within_two_years_before_admission(completed, status, check) -> None:
    people = roster(*(fresh(f"s{i:02}") for i in range(10)))  # 상한 10% = one student
    out = compute_lang_new(people, [], [LangClaimIn("s00", 5, completed_on=completed)], ctx())
    r = next(r for r in out.rows if r.student_no == "s00")
    assert (r.claim_status, r.completion_check, r.completed_on) == (status, check, completed)
    assert out.after.numerator == (1 if status == "counted" else 0)
    assert any("확인 필요" in w for w in out.after.warnings) is (completed is None)


def test_a_claim_outside_the_period_does_not_use_the_cap() -> None:
    people = roster(*(fresh(f"s{i:02}") for i in range(10)))
    out = compute_lang_new(people, [], [LangClaimIn("s00", 5, completed_on=date(2020, 1, 1)),
                                        LangClaimIn("s01", 5, completed_on=date(2025, 12, 1)),
                                        LangClaimIn("s02", 6)], ctx())
    status = {r.student_no: (r.claim_status, r.completion_check) for r in out.rows if r.claim_code}
    assert status == {"s00": ("completion_out", "not_met"), "s01": ("counted", "met"), "s02": ("counted", None)}


def test_the_term_start_stands_in_for_a_blank_admission_date() -> None:
    start, end = completion_window(fresh("a", None), ctx().rules)
    assert (start.year, end.year) == (2024, 2026) and (start.month, start.day) == (end.month, end.day)


def test_the_day_of_admission_is_a_setting() -> None:
    """개정 8, answer 3: accepted until 재단 answers; then only the rule changes."""
    c = ctx()
    off = replace(c, rules=replace(c.rules, _cache={}, rules=[
        replace(r, value_text="N") if r.indicator == "LANG_CAP_COMPLETION_SAME_DAY" else r for r in c.rules.rules]))
    s = fresh("a", date(2026, 3, 2))
    assert completion_window(s, c.rules)[1] == date(2026, 3, 2) and completion_window(s, off.rules)[1] == date(2026, 3, 1)
