"""WO-07 — 중도탈락률, 불법체류율 (참고용).

The WO §9 acceptance cases (TC-08~09) are in test_tc_wo.py; see docs/ieqas-test-cases.md.
"""

from datetime import date
from decimal import Decimal

import pytest

from ieqas.calc.dropout import DropoutDisclosureIn, compute_dropout, roster_recount
from ieqas.calc.illegal_stay import IllegalStayIn, compute_illegal_stay
from tests.builders import ctx, roster, student

# ───────────── 중도탈락률 ─────────────


def test_dropout_rate_rounds_half_up_and_uses_size_band() -> None:
    out = compute_dropout(DropoutDisclosureIn(800, 51), {}, ctx("monitoring", "univ4", total_foreign_count=800))
    assert out.before.ratio == Decimal("6.38")  # 6.375
    assert out.before.threshold == "500명 이상 1000명 미만 6.5% 미만"
    assert out.before.judgment == "met"
    assert out.before.cells == {"dropped": 51, "enrolled": 800}


def test_dropout_band_uses_total_a_not_degree_enrolled() -> None:
    out = compute_dropout(DropoutDisclosureIn(800, 51), {}, ctx("monitoring", "univ4", total_foreign_count=1200))
    assert out.before.threshold == "1000명 이상 6% 미만"
    assert out.before.judgment == "not_met"


def test_dropout_band_falls_back_to_enrolled_with_warning() -> None:
    out = compute_dropout(DropoutDisclosureIn(800, 51), {}, ctx("new", "univ4"))
    assert out.before.detail["band_n"] == 800
    assert any("외국인 유학생 수가 없어" in w for w in out.before.warnings)


@pytest.mark.parametrize(
    ("school_type", "band_n", "enrolled", "dropped", "judgment"),
    [("univ4", 99, 100, 7, "met"), ("univ4", 100, 100, 7, "not_met"),  # 7.00 is not < 7
     ("college", 99, 100, 8, "met"), ("college", 1000, 1000, 70, "not_met"), ("grad_univ", 10, 10, 0, "met")],
)
def test_dropout_band_edges(school_type: str, band_n: int, enrolled: int, dropped: int, judgment: str) -> None:
    out = compute_dropout(DropoutDisclosureIn(enrolled, dropped), {},
                          ctx("monitoring", school_type, total_foreign_count=band_n))
    assert out.before.judgment == judgment


def test_dropout_after_uses_claimed_values() -> None:
    out = compute_dropout(DropoutDisclosureIn(800, 60, claimed_dropped=45), {},
                          ctx("monitoring", total_foreign_count=800))
    assert (out.before.ratio, out.after.ratio) == (Decimal("7.50"), Decimal("5.63"))
    assert (out.before.judgment, out.after.judgment) == ("not_met", "met")
    assert out.after.cells == {"dropped": 45, "enrolled": 800}


def test_dropout_missing_and_zero_and_survey() -> None:
    missing = compute_dropout(None, {}, ctx("monitoring"))
    assert missing.before.status == "missing_input" and missing.before.judgment is None
    zero = compute_dropout(DropoutDisclosureIn(0, 0), {}, ctx("monitoring", total_foreign_count=0))
    assert zero.before.status == "not_computable" and zero.before.judgment == "not_met"
    assert compute_dropout(DropoutDisclosureIn(10, 1), {}, ctx("survey")) is None


def test_dropout_roster_recount_and_mismatch_warning() -> None:
    s = roster(
        student("a"), student("leave", enrollment_status="휴학", status_changed_on=date(2025, 3, 10)),  # 재적
        student("w", enrollment_status="자퇴", status_changed_on=date(2025, 10, 1)),
        student("x", enrollment_status="제적", status_changed_on=date(2026, 2, 28)),
        student("late_w", enrollment_status="자퇴", status_changed_on=date(2026, 3, 1)),  # after the window
        student("new_w", admission_date=date(2025, 9, 1), admission_term="2025-2", enrollment_status="자퇴",
                status_changed_on=date(2025, 11, 1)),  # dropped in window, not 재적 on 4.1
        student("grad", enrollment_status="졸업", status_changed_on=date(2026, 2, 20)),
        student("pro", program_level="전문기술석사"),
    )
    recount = roster_recount(s, ctx("monitoring", "univ4"))
    assert (recount["enrolled"], recount["dropped"]) == (6, 3)
    out = compute_dropout(DropoutDisclosureIn(6, 2), s, ctx("monitoring", total_foreign_count=6))
    assert "명단 재계산(재적 6명·탈락 3명)이 공시값(재적 6명·탈락 2명)과 다릅니다" in out.before.warnings


# ───────────── 불법체류율 ─────────────


def _ill(track: str, school_type: str, enrolled: int, count: int, **kw):
    return compute_illegal_stay([], {}, ctx(track, school_type, enrolled_foreign_count=enrolled,
                                            illegal_stay_count_official=count), **kw)


@pytest.mark.parametrize(
    ("school_type", "enrolled", "count", "judgment", "threshold"),
    [("univ4", 49, 1, "met", "50명 미만 1명 이하"), ("univ4", 49, 2, "not_met", "50명 미만 1명 이하"),
     ("univ4", 120, 3, "met", "100명 이상 150명 미만 3명 이하"), ("univ4", 120, 4, "not_met", None),
     ("univ4", 500, 10, "not_met", "150명 이상 1000명 미만 2% 미만"), ("univ4", 1000, 9, "met", "1000명 이상 1% 미만"),
     ("univ4", 1000, 10, "not_met", None), ("college", 30, 2, "met", "30명 이상 100명 미만 2명 이하"),
     ("grad_univ", 30, 2, "not_met", "50명 미만 1명 이하")],
)
def test_illegal_primary_bands(school_type: str, enrolled: int, count: int, judgment: str, threshold: str | None) -> None:
    out = _ill("monitoring", school_type, enrolled, count)
    assert out.before.judgment == judgment
    if threshold:
        assert out.before.threshold == threshold


@pytest.mark.parametrize(
    ("enrolled", "count", "passed", "judgment", "rule"),
    [(500, 10, True, "met", "alt"), (500, 15, True, "not_met", "primary"), (150, 5, True, "met", "alt"),
     (150, 6, True, "not_met", "primary"), (500, 10, False, "not_met", "primary")],
)
def test_illegal_alternative_rate_after_dropout_pass(enrolled: int, count: int, passed: bool, judgment: str,
                                                  rule: str) -> None:
    out = _ill("monitoring", "univ4", enrolled, count, dropout_passed=passed)
    assert out.before.judgment == judgment
    assert out.before.detail["rule"] == rule


@pytest.mark.parametrize(
    ("school_type", "enrolled", "count", "judgment"),
    [("univ4", 19, 2, "poor"), ("univ4", 19, 1, "not_poor"), ("univ4", 25, 2, "not_poor"), ("univ4", 25, 3, "poor"),
     ("univ4", 40, 2, "poor"), ("univ4", 41, 2, "not_poor"), ("college", 299, 23, "not_poor"),
     ("college", 300, 15, "poor"), ("grad_univ", 100, 8, "poor")],
)
def test_illegal_survey_poor_bands(school_type: str, enrolled: int, count: int, judgment: str) -> None:
    out = _ill("survey", school_type, enrolled, count, dropout_passed=True)  # no alternative in 실태조사
    assert out.before.judgment == judgment


def test_illegal_estimate_from_form5_window() -> None:
    s = roster(*(student(f"s{i}") for i in range(10)))
    records = [IllegalStayIn("s1", date(2025, 4, 1)), IllegalStayIn("s2", date(2025, 4, 2)),
               IllegalStayIn("s2", date(2025, 8, 1)), IllegalStayIn("s3", date(2026, 4, 1)),
               IllegalStayIn("s4", date(2026, 4, 2)), IllegalStayIn("zz", date(2025, 12, 1))]
    out = compute_illegal_stay(records, s, ctx("monitoring", "univ4"))
    assert out.before.cells == {"count": 3, "enrolled": 10}
    assert out.before.detail["source"] == "estimate"
    assert out.before.detail["window"] == ["2025-04-01", "2026-04-01"]
    assert any(w.startswith("참고용 추정") for w in out.before.warnings)
    assert any("4.1 재적(재학·휴학)" in w for w in out.before.warnings)
    assert any("학생 명단에 없는 학번 1명: zz" in w for w in out.before.warnings)


def test_illegal_rate_tie_and_no_claim_stage() -> None:
    out = _ill("monitoring", "univ4", 800, 1)
    assert out.before.ratio == Decimal("0.13")  # 0.125
    assert out.after.stage == "after"
    assert (out.after.ratio, out.after.judgment, out.after.cells) == (out.before.ratio, out.before.judgment,
                                                                       out.before.cells)
    assert out.before.detail["reference_only"] is True


def test_illegal_zero_enrolled_is_not_computable() -> None:
    out = _ill("monitoring", "univ4", 0, 0)
    assert out.before.status == "not_computable" and out.before.judgment == "not_met"
    assert _ill("survey", "univ4", 0, 0).before.judgment == "poor"
