"""IEQAS v2.3 acceptance tests TC-01 ~ TC-12 and TC-15 (pure: no database).

These follow the final work order §9 definitions (WO v2.3 개정 2). "모든 경계값 테스트는 기준값 바로 위·정확히 같은
값·바로 아래 3개를 한 쌍으로 돌리고, 소명 전·후를 각각 확인한다": every boundary test runs the triple just below /
exactly equal / just above, once with the value reached before 소명 (소명 전) and once with it reached only through
the indicator's own 소명 input (소명 후). Thresholds are read from the seeded rules, and each test first checks that
the rule says what the WO says.

The stored side (TC-13 대학원대학, TC-14 공시 대조, TC-15 on stored rows, TC-16 다중 테넌트) is in test_tc_wo_db.py.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from ieqas.calc.dropout import DropoutClaimIn, DropoutDisclosureIn, compute_dropout
from ieqas.calc.illegal_stay import IllegalStayIn, compute_illegal_stay
from ieqas.calc.language import LangClaimIn, LanguageScoreIn, compute_lang_enrolled, compute_lang_new
from ieqas.calc.law_edu import LawAttendanceIn, LawProgramIn, compute_law_edu
from ieqas.calc.tuition import DomesticIn, TuitionRecordIn, classify_records, compute_tuition
from ieqas.calc.types import CalcContext
from ieqas.calc.verdict import compute_verdict
from ieqas.calc.video30 import compute_video30
from ieqas.pipeline import TenantData, calculate
from ieqas.rules.engine import RuleNotFound, RuleSet
from ieqas.rules.loader import load_seed_rules, seed_ruleset
from tests import ieqas_sample as sample
from tests.builders import roster, student

MET, NOT_MET, POOR, NOT_POOR = "met", "not_met", "poor", "not_poor"
CAPITAL_TRACKS = ("new", "monitoring")  # the tracks with a pass standard (실태조사 judges 부실)
SEED = load_seed_rules()  # parsed once; a RuleSet keeps its own lookup cache


def ctx(track: str = "monitoring", school_type: str = "univ4", **kwargs) -> CalcContext:
    """``tests.builders.ctx`` without re-reading the seed file on every call."""
    rules = RuleSet(SEED, track=track, school_type=school_type, course_type="degree", year=2026)
    return CalcContext(track=track, school_type=school_type, rules=rules, **kwargs)


def fresh(no: str, **kw):
    """A 2026-1 신입 student (admitted 2026-03-01)."""
    return student(no, admission_term="2026-1", admission_date=date(2026, 3, 1), **kw)


def topik(no: str, level: int, row: int = 1) -> LanguageScoreIn:
    return LanguageScoreIn(row, no, "TOPIK", None, f"{level}급", date(2025, 12, 1))


# ───────────── TC-01 대상 ─────────────
# 등록금 경계 (수도권 4년제): 외국인 비율 79.99 / 80.00 / 80.01 → 미충족 / 충족 / 충족.
# 내국인: 2 semesters × (1 student, 10,000,000원) → ④ 2, ⑤ 20,000천원, ⑥ 0, i.e. 10,000천원 per student,
# so one foreign student billed X원 gives ROUND(X/1000/10,000×100, 2) = X/100,000.

PAID = date(2025, 9, 1)  # 2025-2, before the option-1 basis date (2025-10-01)
LATE = date(2025, 12, 1)  # after the basis date: counted only through 소명
DOMESTIC = [DomesticIn("2025-2", 1, 10_000_000, 0), DomesticIn("2026-1", 1, 10_000_000, 0)]
TUITION_TRIPLE = [("79.99", NOT_MET), ("80.00", MET), ("80.01", MET)]


def tuition_row(row: int, no: str, billed: int, *, claim: bool = False, semester: str = "2025-2",
                **kw) -> TuitionRecordIn:
    """A complete form (6) row (환불여부 entered, no scholarship); a 소명자 paid late, so only 소명 lets it in."""
    kw.setdefault("refunded", False)
    kw.setdefault("paid_date", LATE if claim else PAID)
    return TuitionRecordIn(row_no=row, student_no=no, semester=semester, billed_amount=billed, is_claim=claim, **kw)


def won_for(ratio: str) -> int:
    """The 고지액 (원) of one foreign student whose ratio against DOMESTIC is ``ratio``."""
    return int(Decimal(ratio) * 100_000)


def capital_tuition_rule(c):
    rule = c.rules.get("TUITION", variant="capital")
    assert (rule.comparator, rule.value, rule.outcome) == ("gte", Decimal(80), "pass")  # WO: 수도권 4년제 80% 이상
    return rule


@pytest.mark.parametrize("track", CAPITAL_TRACKS)
@pytest.mark.parametrize(("ratio", "judgment"), TUITION_TRIPLE)
def test_tc01_tuition_boundary_capital_univ4_before_claims(track: str, ratio: str, judgment: str) -> None:
    c = ctx(track, "univ4", is_capital=True)
    rule = capital_tuition_rule(c)
    billed = won_for(ratio)
    out = compute_tuition([tuition_row(1, "s1", billed)], roster(student("s1")), DOMESTIC, c)
    assert out.before.cells == {"b": 1, "c": billed // 1000, "d": 0, "e": 2, "f": 20_000, "g": 0}
    assert (out.before.ratio, out.before.judgment) == (Decimal(ratio), judgment)
    # No 소명: 소명 후 carries the same boundary value and judgment.
    assert (out.after.cells, out.after.ratio, out.after.judgment) == (out.before.cells, Decimal(ratio), judgment)
    assert out.before.threshold == out.after.threshold == rule.threshold_text == "80% 이상"


@pytest.mark.parametrize("track", CAPITAL_TRACKS)
@pytest.mark.parametrize(("ratio", "judgment"), TUITION_TRIPLE)
def test_tc01_tuition_boundary_capital_univ4_after_claims(track: str, ratio: str, judgment: str) -> None:
    # s1 counts in both stages (60.00); s2 paid after the basis date and is a 소명자, so only 소명 후 adds it:
    # ((6,000 + B) / 2) / 10,000 × 100 = ratio.
    c = ctx(track, "univ4", is_capital=True)
    capital_tuition_rule(c)
    claim_billed = 2 * won_for(ratio) - 6_000_000
    records = [tuition_row(1, "s1", 6_000_000), tuition_row(2, "s2", claim_billed, claim=True)]
    out = compute_tuition(records, roster(student("s1"), student("s2")), DOMESTIC, c)
    assert (out.before.cells["b"], out.before.ratio, out.before.judgment) == (1, Decimal("60.00"), NOT_MET)
    assert out.after.cells["b"] == 2
    assert (out.after.ratio, out.after.judgment) == (Decimal(ratio), judgment)
    assert out.after.detail["claims"]["counted"] == 1


# ───────────── TC-02 대상 ─────────────
# 등록금 반올림: 비율 79.995 → 소수 둘째 자리 반올림 후 80.00, 충족. The triple around the tie:
# 79.994 → 79.99 (미충족), 79.995 → 80.00 (충족), 79.996 → 80.00 (충족).

ROUNDING_CASES = [
    ([8_000_000] * 4 + [7_997_000], "79.994", "79.99", NOT_MET),  # 39,997천원 / 5
    ([8_000_000, 7_999_000], "79.995", "80.00", MET),  # 15,999천원 / 2
    ([8_000_000] * 4 + [7_998_000], "79.996", "80.00", MET),  # 39,998천원 / 5
]


def _raw_tuition_ratio(cells: dict) -> Decimal:
    c, d, b, e, f, g = (Decimal(cells[k]) for k in "cdbefg")
    return ((c - d) / b) / ((f - g) / e) * 100


@pytest.mark.parametrize(("amounts", "raw", "rounded", "judgment"), ROUNDING_CASES)
def test_tc02_tuition_ratio_rounds_half_up_at_the_second_decimal(amounts: list[int], raw: str, rounded: str,
                                                                judgment: str) -> None:
    # The same amounts again as 소명자 rows: 소명 후 doubles ① and ② and lands on the same unrounded value.
    c = ctx("monitoring", "univ4", is_capital=True)
    capital_tuition_rule(c)
    n = len(amounts)
    records = [tuition_row(i + 1, f"s{i}", a) for i, a in enumerate(amounts)]
    records += [tuition_row(n + i + 1, f"s{n + i}", a, claim=True) for i, a in enumerate(amounts)]
    out = compute_tuition(records, roster(*(student(f"s{i}") for i in range(2 * n))), DOMESTIC, c)
    for value, b in ((out.before, n), (out.after, 2 * n)):
        assert value.cells["b"] == b
        assert _raw_tuition_ratio(value.cells) == Decimal(raw)
        assert (value.ratio, value.judgment) == (Decimal(rounded), judgment)


# ───────────── TC-03 대상 ─────────────
# 등록금 명단 규칙: 분할납부 미완납·휴학·환불은 제외, 두 학기 등록자는 2회 집계.


def test_tc03_tuition_roster_excludes_unpaid_split_leave_and_refund_and_counts_two_semesters_twice() -> None:
    students = roster(
        student("split_late"), student("split_open"),
        student("leave", enrollment_status="휴학", status_changed_on=date(2025, 10, 15)),  # 휴학 during 2025-2
        student("refund"), student("twice"), student("ok"),
    )
    records = [
        tuition_row(1, "split_late", 4_000_000, payment_method="분할", paid_date=date(2025, 11, 30)),  # 기준일 후 완납
        tuition_row(2, "split_open", 4_000_000, payment_method="분할", paid_date=None),  # 아직 미완납
        tuition_row(3, "leave", 4_000_000),
        tuition_row(4, "refund", 4_000_000, refunded=True),
        tuition_row(5, "twice", 4_000_000),
        tuition_row(6, "twice", 4_000_000, semester="2026-1", paid_date=date(2026, 2, 20)),
        tuition_row(7, "ok", 4_000_000),
    ]
    c = ctx("monitoring", "univ4", is_capital=True)
    rows = {r.row_no: r for r in classify_records(records, students, c)}
    assert {no: r.reasons for no, r in rows.items() if not r.included_before} == {
        1: ["분할납부 미완료"], 2: ["분할납부 미완료"], 3: ["휴학 (학적: 해당 학기 미이수)"], 4: ["환불"]}
    assert {no for no, r in rows.items() if r.included_before} == {5, 6, 7}
    assert [(r.semester, r.student_no) for r in rows.values() if r.student_no == "twice"] == [
        ("2025-2", "twice"), ("2026-1", "twice")]

    out = compute_tuition(records, students, DOMESTIC, c)
    for value in (out.before, out.after):  # no 소명: the same rows in both stages
        assert (value.cells["b"], value.cells["c"]) == (3, 12_000)  # 'twice' counts once per semester
        assert value.status == "ok"
    assert sum(1 for r in out.rows if r.student_no == "twice" and r.included_after) == 2


# ───────────── TC-04 대상 ─────────────
# 법령교육 경계: 이수율 59.99 / 60.00 (/ 60.01) → 미충족 / 충족 (/ 충족); 교육 59분 / 60분 (/ 61분) → 59분은 산입 제외.
# (n, participants) with ROUND(p/n×100, 2) exactly on each point.

LAW_DAY = date(2025, 5, 10)  # inside the option-1 window 2025-03-01 ~ 2026-02-28
LAW_TRIPLE = [((1337, 802), "59.99", NOT_MET), ((5, 3), "60.00", MET), ((1338, 803), "60.01", MET)]


def law_rule(c):
    rule = c.rules.get("LAW_EDU")
    assert (rule.comparator, rule.value, rule.outcome) == ("gte", Decimal(60), "pass")  # WO: 이수율 60% 이상
    return rule


def law_case(n: int, done: int, claimed: int = 0, minutes: int = 60):
    """n students 재학 on the basis date; ``done`` completed P1, the last ``claimed`` of them as 소명자."""
    nos = [f"L{i:04d}" for i in range(n)]
    program = LawProgramIn("P1", "한국법령 이해교육", LAW_DAY, minutes, True)
    attendance = [LawAttendanceIn(i + 1, nos[i], "P1", True, is_claim=i >= done - claimed) for i in range(done)]
    return roster(*(student(no) for no in nos)), [program], attendance


@pytest.mark.parametrize("track", CAPITAL_TRACKS)
@pytest.mark.parametrize(("size", "rate", "judgment"), LAW_TRIPLE)
def test_tc04_law_rate_boundary_before_claims(track: str, size: tuple[int, int], rate: str, judgment: str) -> None:
    c = ctx(track)
    law_rule(c)
    n, p = size
    out = compute_law_edu(*law_case(n, p), c)
    assert out.before.cells == {"enrolled": n, "participants": p}
    assert (out.before.ratio, out.before.judgment) == (Decimal(rate), judgment)
    assert (out.after.cells, out.after.ratio, out.after.judgment) == (out.before.cells, Decimal(rate), judgment)


@pytest.mark.parametrize("track", CAPITAL_TRACKS)
@pytest.mark.parametrize(("size", "rate", "judgment"), LAW_TRIPLE)
def test_tc04_law_rate_boundary_after_claims(track: str, size: tuple[int, int], rate: str, judgment: str) -> None:
    c = ctx(track)
    law_rule(c)
    n, p = size
    out = compute_law_edu(*law_case(n, p, claimed=2), c)  # two of the p are 소명자: 소명 후 only
    assert out.before.cells == {"enrolled": n, "participants": p - 2}
    assert out.before.judgment == NOT_MET
    assert out.after.cells == {"enrolled": n, "participants": p}
    assert (out.after.ratio, out.after.judgment) == (Decimal(rate), judgment)
    assert out.after.detail["claims"]["counted"] == 2


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_tc04_law_session_minutes_boundary(delta: int) -> None:
    c = ctx("monitoring")
    minimum = c.rules.get("LAW_EDU_MIN_MINUTES")
    assert (minimum.comparator, minimum.value) == ("gte", Decimal(60))  # WO: 1시간(60분) 이상
    minutes = int(minimum.value) + delta
    counted = delta >= 0

    before = compute_law_edu(*law_case(10, 6, minutes=minutes), c)  # 6 of 10 completed (60.00 if counted)
    assert before.programs[0].qualifies is counted
    assert before.before.cells["participants"] == (6 if counted else 0)
    assert before.before.judgment == (MET if counted else NOT_MET)
    assert (before.after.cells, before.after.judgment) == (before.before.cells, before.before.judgment)
    if not counted:
        assert before.programs[0].reasons == [f"교육시간 {minimum.threshold_text} 아님"]

    after = compute_law_edu(*law_case(10, 6, claimed=6, minutes=minutes), c)  # all six as 소명자
    assert after.before.cells["participants"] == 0
    assert after.after.cells["participants"] == (6 if counted else 0)
    assert after.after.judgment == (MET if counted else NOT_MET)
    status = after.after.detail["claim_status"]["L0000"]
    if counted:
        assert status == {"status": "counted", "note": None}
    else:
        assert status["status"] == "not_counted" and f"교육시간 {minimum.threshold_text} 아님" in status["note"]


# ───────────── TC-05 대상 ─────────────
# 법령교육 중복: 한 학생이 2개 프로그램 이수 → 이수자 1명으로 집계.

P1 = LawProgramIn("P1", "한국법령 이해교육 1차", date(2025, 5, 10), 60, True)
P2 = LawProgramIn("P2", "한국법령 이해교육 2차", date(2025, 11, 10), 90, True)


def test_tc05_student_with_two_programs_counts_once() -> None:
    students = roster(*(student(f"L{i}") for i in range(5)))
    attendance = [
        LawAttendanceIn(1, "L0", "P2", True), LawAttendanceIn(2, "L0", "P1", True),  # L0 twice
        LawAttendanceIn(3, "L1", "P2", True),
        LawAttendanceIn(4, "L2", "P1", True, is_claim=True), LawAttendanceIn(5, "L2", "P2", True, is_claim=True),
        LawAttendanceIn(6, "L0", "P2", True, is_claim=True),  # a 소명 for someone already counted
    ]
    out = compute_law_edu(students, [P2, P1], attendance, ctx("monitoring"))
    assert out.before.cells == {"enrolled": 5, "participants": 2}  # L0 once, L1
    assert out.after.cells == {"enrolled": 5, "participants": 3}  # + L2 once
    assert (out.before.ratio, out.after.ratio) == (Decimal("40.00"), Decimal("60.00"))
    # Each student sits under their earliest program, so the per-program counts add up to ② without double counting.
    assert {p.program_id: (p.count_before, p.count_after) for p in out.programs} == {"P1": (1, 2), "P2": (1, 1)}
    assert sum(p.count_after for p in out.programs) == out.after.cells["participants"]
    assert out.after.detail["claim_status"]["L0"]["status"] == "already_met"
    assert out.after.detail["claims_counted"] == ["L2"]


# ───────────── TC-06 대상 ─────────────
# 언어 신입 경계: 충족률 39.99 / 40.00 (/ 40.01) → 미충족 / 충족 (/ 충족). (n, met) give each point exactly.

LANG_TRIPLE = [((1338, 535), "39.99", NOT_MET), ((5, 2), "40.00", MET), ((1337, 535), "40.01", MET)]
GOOD_TOPIK, FAILING_TOPIK = 6, 1  # above / below every TOPIK minimum in the rules


def lang_rule(c, indicator: str):
    rule = c.rules.get(indicator)
    assert (rule.comparator, rule.value, rule.outcome) == ("gte", Decimal(40), "pass")  # WO: 40% 이상
    return rule


def new_claim_code(c) -> int:
    """A 신입 소명 code outside the 자체평가 cap and the 영어권 column (⑥ 국내 학교 졸업)."""
    code = 6
    assert code not in (int(c.rules.number("LANG_CAP_CODE")), int(c.rules.number("LANG_NEW_COUNTRY_CODE")))
    return code


def enrolled_claim_code(c) -> int:
    """A 재학 소명 code with no special rule (⑤ 국내 학교 졸업)."""
    code = 5
    assert code not in (int(c.rules.number("LANG_ENR_EXCLUDE_NEW_CODE")), int(c.rules.number("LANG_ENR_CLAIM1_CODE")))
    return code


def lang_case(c, indicator: str, n: int, met: int, claimed: int = 0):
    """n students of the indicator's population; ``met - claimed`` meet by TOPIK, ``claimed`` more by a 소명."""
    new = indicator == "LANG_NEW"
    nos = [f"{'N' if new else 'E'}{i:04d}" for i in range(n)]
    students = roster(*((fresh if new else student)(no) for no in nos))
    by_test = met - claimed
    scores = [topik(no, GOOD_TOPIK) for no in nos[:by_test]] or [topik(nos[0], FAILING_TOPIK)]
    code = new_claim_code(c) if new else enrolled_claim_code(c)
    claims = [LangClaimIn(no, code) for no in nos[by_test:met]]
    return students, scores, claims


def lang_outcome(c, indicator: str, n: int, met: int, claimed: int = 0):
    compute = compute_lang_new if indicator == "LANG_NEW" else compute_lang_enrolled
    return compute(*lang_case(c, indicator, n, met, claimed), c)


@pytest.mark.parametrize("track", CAPITAL_TRACKS)
@pytest.mark.parametrize(("size", "rate", "judgment"), LANG_TRIPLE)
def test_tc06_lang_new_boundary_before_claims(track: str, size: tuple[int, int], rate: str, judgment: str) -> None:
    c = ctx(track)
    lang_rule(c, "LANG_NEW")
    n, met = size
    out = lang_outcome(c, "LANG_NEW", n, met)
    assert (out.before.numerator, out.before.denominator) == (met, n)
    assert (out.before.ratio, out.before.judgment) == (Decimal(rate), judgment)
    assert (out.after.ratio, out.after.judgment) == (Decimal(rate), judgment)


@pytest.mark.parametrize("track", CAPITAL_TRACKS)
@pytest.mark.parametrize(("size", "rate", "judgment"), LANG_TRIPLE)
def test_tc06_lang_new_boundary_after_claims(track: str, size: tuple[int, int], rate: str, judgment: str) -> None:
    c = ctx(track)
    lang_rule(c, "LANG_NEW")
    n, met = size
    out = lang_outcome(c, "LANG_NEW", n, met, claimed=2)  # two reach the standard only through 소명
    assert out.before.numerator == met - 2 and out.before.judgment == NOT_MET
    assert (out.after.numerator, out.after.denominator) == (met, n)
    assert out.after.cells["n7"] == 2  # 기타 소명 (학위과정)
    assert (out.after.ratio, out.after.judgment) == (Decimal(rate), judgment)


# ───────────── TC-07 대상 ─────────────
# 언어 자체평가 상한: 소명 후 인정 추가분이 12%p → 신규·모니터링은 10%p까지, 실태조사는 5%p까지만 반영.
# 100 신입 students, 30 meet by TOPIK (30.00); the 자체평가 code (⑤ 어학연수기관) is capped at cap% of ⑨+⑩.

CAPS = [("new", 10), ("monitoring", 10), ("survey", 5)]


def cap_case(c, self_assessed: int, other: int = 0):
    code = int(c.rules.number("LANG_CAP_CODE"))
    nos = [f"N{i:03d}" for i in range(100)]
    claims = [LangClaimIn(no, code) for no in nos[30:30 + self_assessed]]
    claims += [LangClaimIn(no, new_claim_code(c)) for no in nos[30 + self_assessed:30 + self_assessed + other]]
    return roster(*(fresh(no) for no in nos)), [topik(no, GOOD_TOPIK) for no in nos[:30]], claims


def cap_rule(c, percent: int):
    rule = c.rules.get("LANG_CAP")
    assert (rule.comparator, rule.value, rule.unit) == ("lte", Decimal(percent), "%p")
    return rule


@pytest.mark.parametrize(("track", "cap"), CAPS)
def test_tc07_self_assessment_extra_of_12_points_is_capped(track: str, cap: int) -> None:
    c = ctx(track)
    cap_rule(c, cap)
    out = compute_lang_new(*cap_case(c, 12), c)
    assert out.before.ratio == Decimal("30.00")  # 소명 전 has no 소명 at all
    assert out.after.ratio == Decimal("30.00") + cap  # +12%p claimed, +cap%p kept
    assert {k: out.after.detail["cap"][k] for k in ("limit", "used", "dropped")} == {
        "limit": cap, "used": cap, "dropped": 12 - cap}
    assert sum(1 for r in out.rows if r.claim_status == "over_cap") == 12 - cap
    assert any(f"상한({cap}명)" in w for w in out.after.warnings)


@pytest.mark.parametrize(("track", "cap"), CAPS)
@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_tc07_self_assessment_cap_boundary(track: str, cap: int, delta: int) -> None:
    c = ctx(track)
    cap_rule(c, cap)
    out = compute_lang_new(*cap_case(c, cap + delta), c)
    kept = min(cap + delta, cap)
    assert out.before.ratio == Decimal("30.00")
    assert out.after.ratio == Decimal("30.00") + kept
    assert out.after.detail["cap"]["dropped"] == max(delta, 0)


@pytest.mark.parametrize(("track", "cap"), CAPS)
def test_tc07_cap_applies_to_self_assessment_only(track: str, cap: int) -> None:
    c = ctx(track)
    cap_rule(c, cap)
    out = compute_lang_new(*cap_case(c, 0, other=12), c)  # 12%p by another code (⑥ 국내 학교 졸업)
    assert out.after.ratio == Decimal("42.00")
    assert out.after.detail["cap"]["dropped"] == 0


# ───────────── TC-08 대상 ─────────────
# 중도탈락 규모 경계 (4년제): 유학생 99 / 100 / 499 / 500 / 999 / 1,000명 → 기준 8 / 7 / 7 / 6.5 / 6.5 / 6% (미만).
# Each band edge as a triple (just below / equal / just above). The size is 전체 유학생 (공시 4-바-2 총계 A).

BANDS = [(99, "8"), (100, "7"), (101, "7"), (499, "7"), (500, "6.5"), (501, "6.5"), (999, "6.5"), (1000, "6"),
         (1001, "6")]
WINDOW_DROP = date(2025, 9, 1)  # inside the dropout window 2025-03-01 ~ 2026-02-28


@pytest.mark.parametrize("track", CAPITAL_TRACKS)
@pytest.mark.parametrize(("total", "percent"), BANDS)
def test_tc08_dropout_size_band_sets_the_threshold(track: str, total: int, percent: str) -> None:
    c = ctx(track, "univ4", total_foreign_count=total)
    rule = c.rules.tier("DROPOUT", total)
    assert (rule.comparator, rule.value) == ("lt", Decimal(percent))
    # 학위과정 재적 1,000 (not the band size), 중도탈락 exactly at the standard: 미만 fails; one 소명 passes.
    dropped = int(Decimal(percent) * 10)
    students = roster(student("D1", enrollment_status="자퇴", status_changed_on=WINDOW_DROP))
    out = compute_dropout(DropoutDisclosureIn(1000, dropped), students, c, [DropoutClaimIn("D1", 1)])
    expected = f"{rule.band_text} {rule.threshold_text}"
    assert expected.endswith(f"{percent}% 미만")
    assert out.before.threshold == out.after.threshold == expected
    assert out.before.detail["band_n"] == out.after.detail["band_n"] == total
    assert (out.before.ratio, out.before.judgment) == (Decimal(percent).quantize(Decimal("0.01")), NOT_MET)
    assert (out.after.numerator, out.after.judgment) == (dropped - 1, MET)


# ───────────── TC-09 대상 ─────────────
# 중도탈락 산식: 불법체류자를 소명으로 제외 시도 → 거부, 사유 안내.

ILLEGAL_NOTE = "불법체류 기록이 있는 학생은 2학기 미만 수료자 소명으로만 제외할 수 있습니다"


def _dropout_school(claims: list[DropoutClaimIn], illegal: list[str]) -> TenantData:
    students = roster(*(student(f"D{i}", enrollment_status="자퇴", status_changed_on=WINDOW_DROP) for i in range(1, 5)))
    return TenantData(students=students, dropout=DropoutDisclosureIn(100, 8), claims_dropout=claims,
                      illegal=[IllegalStayIn(no, date(2025, 10, 1)) for no in illegal])


def test_tc09_illegal_stayer_cannot_be_taken_off_the_dropouts_by_claim() -> None:
    c = ctx("monitoring", "univ4", total_foreign_count=100)
    allowed = {int(x) for x in c.rules.items("DROPOUT_CLAIM_ILLEGAL_CODES")}
    refused = sorted({int(x) for x in c.rules.items("DROPOUT_CLAIM_CODES")} - allowed)
    assert refused == [2, 3]  # 편입·재입학, 기타
    claims = [DropoutClaimIn(f"D{i}", code) for i, code in enumerate(refused, start=1)]
    dropout = calculate(_dropout_school(claims, ["D1", "D2"]), c).outcomes["dropout"]
    assert [(r.student_no, r.counted, r.notes) for r in dropout.rows] == [
        ("D1", False, [ILLEGAL_NOTE]), ("D2", False, [ILLEGAL_NOTE])]
    assert (dropout.before.numerator, dropout.after.numerator) == (8, 8)  # not taken off
    assert dropout.after.ratio == dropout.before.ratio == Decimal("8.00")
    assert dropout.after.detail["claims"]["counted"] == 0

    # The same claims for students without an illegal-stay record do come off: the refusal is the record's.
    control = calculate(_dropout_school(claims, []), c).outcomes["dropout"]
    assert [r.counted for r in control.rows] == [True, True] and control.after.numerator == 6


def test_tc09_two_semester_completer_code_is_the_one_documented_exception() -> None:
    # Rule DROPOUT_CLAIM_ILLEGAL_CODES (01 보고서 C-1 작성방법 2, decision #25): an illegal stayer comes off only
    # with ① 2학기 미만 수료자, and the refusal note above says so.
    c = ctx("monitoring", "univ4", total_foreign_count=100)
    assert c.rules.items("DROPOUT_CLAIM_ILLEGAL_CODES") == ["1"]
    dropout = calculate(_dropout_school([DropoutClaimIn("D1", 1)], ["D1"]), c).outcomes["dropout"]
    assert dropout.rows[0].counted and dropout.after.numerator == 7


# ───────────── TC-10 대상 ─────────────
# 모니터링 종합: 핵심 4개 중 3개 충족 → 충족, 2개 → 미충족. 언어는 신입·재학 모두 40% 이상일 때만 충족.
# Every outcome below is a real indicator calculation, not a stub judgment.


def illegal_outcome(track: str):
    return compute_illegal_stay([], {}, ctx(track, enrolled_foreign_count=100, illegal_stay_count_official=0))


def tuition_outcome(track: str, good: bool):
    billed = won_for("100.00" if good else "50.00")
    return compute_tuition([tuition_row(1, "s1", billed)], roster(student("s1")), DOMESTIC,
                           ctx(track, "univ4", is_capital=True))


def law_outcome(track: str, good: bool):
    return compute_law_edu(*law_case(10, 6 if good else 3), ctx(track))  # 60.00 / 30.00


def dropout_outcome(track: str, good: bool):
    return compute_dropout(DropoutDisclosureIn(100, 5 if good else 10), {}, ctx(track, total_foreign_count=100))


def lang_pair(track: str, new_good: bool, enrolled_good: bool) -> dict:
    c = ctx(track)
    return {"lang_new": lang_outcome(c, "LANG_NEW", 5, 2 if new_good else 0),  # 40.00 / 0.00
            "lang_enrolled": lang_outcome(c, "LANG_ENROLLED", 5, 2 if enrolled_good else 0)}


def monitoring_outcomes(bad: set[str] = frozenset()) -> dict:
    t = "monitoring"
    return {"illegal_stay": illegal_outcome(t), "dropout": dropout_outcome(t, "dropout" not in bad),
            "tuition": tuition_outcome(t, "tuition" not in bad), "law_edu": law_outcome(t, "law_edu" not in bad),
            **lang_pair(t, "lang_new" not in bad, "lang_enrolled" not in bad)}


@pytest.mark.parametrize(
    ("bad", "good", "verdict"),
    [(set(), 4, "pass"), ({"tuition"}, 3, "pass"), ({"lang_enrolled"}, 3, "pass"),
     ({"tuition", "law_edu"}, 2, "fail"), ({"dropout", "lang_new"}, 2, "fail")],
)
def test_tc10_monitoring_needs_three_of_four_core_indicators(bad: set[str], good: int, verdict: str) -> None:
    c = ctx("monitoring")
    need = c.rules.get("VERDICT_CORE_MIN")
    assert (need.comparator, need.value) == ("gte", Decimal(3))  # WO: 핵심 4개 중 3개
    out = compute_verdict(monitoring_outcomes(bad), c)
    assert out.basic.state == "good"
    assert out.counts == {"good": good, "missing": 0, "required": 3, "of": 4}
    assert out.verdict == verdict
    assert out.label == {"pass": "인증 유지 요건 충족 (예상)", "fail": "인증 유지 요건 미충족 (예상)"}[verdict]


LANG_POINTS = {rate: size for size, rate, _ in LANG_TRIPLE}


@pytest.mark.parametrize("new_rate", ["39.99", "40.00", "40.01"])
@pytest.mark.parametrize("enrolled_rate", ["39.99", "40.00", "40.01"])
def test_tc10_language_is_met_only_when_new_and_enrolled_are_both_40(new_rate: str, enrolled_rate: str) -> None:
    c = ctx("monitoring")
    lang_rule(c, "LANG_NEW")
    lang_rule(c, "LANG_ENR")
    outcomes = monitoring_outcomes({"law_edu"})  # 법령 미충족: the verdict now hangs on 언어
    outcomes["lang_new"] = lang_outcome(c, "LANG_NEW", *LANG_POINTS[new_rate])
    outcomes["lang_enrolled"] = lang_outcome(c, "LANG_ENROLLED", *LANG_POINTS[enrolled_rate])
    assert (outcomes["lang_new"].after.ratio, outcomes["lang_enrolled"].after.ratio) == (
        Decimal(new_rate), Decimal(enrolled_rate))
    both = Decimal(new_rate) >= 40 and Decimal(enrolled_rate) >= 40
    out = compute_verdict(outcomes, c)
    language = next(i for i in out.items if i.key == "language")
    assert language.state == ("good" if both else "bad")
    assert out.verdict == ("pass" if both else "fail")  # 3 of 4 with 언어, 2 of 4 without


def test_tc10_verdict_uses_the_after_claim_judgment() -> None:
    # 재학 39.99 and 40.00 have no common small roster, so: 20.00 before, 40.00 after one 소명 (n = 5).
    c = ctx("monitoring")
    outcomes = monitoring_outcomes({"law_edu"})
    outcomes["lang_enrolled"] = lang_outcome(c, "LANG_ENROLLED", 5, 2, claimed=1)
    assert (outcomes["lang_enrolled"].before.judgment, outcomes["lang_enrolled"].after.judgment) == (NOT_MET, MET)
    out = compute_verdict(outcomes, c)
    enrolled = next(i for i in out.items if i.key == "lang_enrolled")
    assert (enrolled.before_judgment, enrolled.judgment) == (NOT_MET, MET)
    assert next(i for i in out.items if i.key == "language").state == "good"
    assert out.verdict == "pass"


# ───────────── TC-11 대상 ─────────────
# 실태조사 종합: 핵심 5개 중 부실 2개 → 비자심사 강화 대상 아님, 3개 → 대상 (and 4 → 대상, the triple).


def survey_outcomes(poor: set[str]) -> dict:
    t = "survey"
    return {"illegal_stay": illegal_outcome(t), "tuition": tuition_outcome(t, "tuition" not in poor),
            "law_edu": law_outcome(t, "law_edu" not in poor),
            "video30": compute_video30(ctx(t, video30_rule_exists="video30" not in poor), "학칙 제40조"),
            **lang_pair(t, "lang_new" not in poor, "lang_enrolled" not in poor)}


@pytest.mark.parametrize(
    ("poor", "verdict"),
    [({"tuition", "law_edu"}, "not_designated"), ({"video30", "lang_enrolled"}, "not_designated"),
     ({"tuition", "law_edu", "video30"}, "designated"), ({"lang_new", "lang_enrolled", "law_edu"}, "designated"),
     ({"tuition", "law_edu", "video30", "lang_new"}, "designated")],
)
def test_tc11_survey_designated_from_three_poor_core_indicators(poor: set[str], verdict: str) -> None:
    c = ctx("survey")
    need = c.rules.get("VERDICT_POOR_MIN")
    assert (need.comparator, need.value, need.outcome) == ("gte", Decimal(3), "poor")  # WO: 5개 중 3개 이상 부실
    outcomes = survey_outcomes(poor)
    assert {k for k, o in outcomes.items() if o.after.judgment == POOR} == poor
    out = compute_verdict(outcomes, c)
    assert out.basic.state == "good"
    assert out.counts == {"poor": len(poor), "missing": 0, "threshold": 3, "of": 5}
    assert out.verdict == verdict
    assert out.label == {"designated": "비자심사 강화대학 지정 대상 (예상)",
                         "not_designated": "비자심사 강화 기준 미해당 (예상)"}[verdict]


# ───────────── TC-12 대상 ─────────────
# 신규 종합: 기본요건 충족, 한 영역 1/3 → 불합격 후보 (영역 2/3 미달). Qualitative sub-indicators (A-1, A-2, B-2,
# B-3, C-3) have no input yet, so 1/3 is reachable only in area C, the one area with two quantitative sub-indicators.


def new_outcomes(bad: set[str] = frozenset()) -> dict:
    t = "new"
    return {"illegal_stay": illegal_outcome(t), "tuition": tuition_outcome(t, "tuition" not in bad),
            "law_edu": law_outcome(t, "law_edu" not in bad), "dropout": dropout_outcome(t, "dropout" not in bad),
            **lang_pair(t, "lang_new" not in bad, "lang_enrolled" not in bad)}


@pytest.mark.parametrize(
    ("bad", "area_c", "verdict"),
    [(set(), (1, 2, "pending"), "on_hold"),  # C can still reach 3/3
     ({"dropout"}, (0, 2, "pending"), "on_hold"),  # C can still reach 2/3
     ({"dropout", "lang_new"}, (0, 1, "not_met"), "fail_candidate"),  # C at most 1/3
     ({"dropout", "lang_enrolled"}, (0, 1, "not_met"), "fail_candidate")],
)
def test_tc12_new_area_that_cannot_reach_two_thirds_is_a_fail_candidate(bad: set[str], area_c: tuple,
                                                                       verdict: str) -> None:
    c = ctx("new")
    need = c.rules.get("VERDICT_AREA_MIN")
    assert (need.comparator, need.value) == ("gte", Decimal(2))  # WO: 영역별 2/3
    out = compute_verdict(new_outcomes(bad), c)
    assert out.basic.state == "good"  # 기본요건 충족
    areas = {a["code"]: a for a in out.areas}
    assert (areas["C"]["good"], areas["C"]["open"], areas["C"]["status"]) == area_c
    assert (areas["C"]["required"], areas["C"]["of"]) == (2, 3)
    assert out.verdict == verdict
    if verdict == "fail_candidate":
        assert out.label.startswith("불합격 후보")
        assert "정량 지표만으로 이미 2/3를 채울 수 없는 영역이 있습니다" in out.warnings
    else:
        assert out.label.startswith("판정 보류")


def test_tc12_failing_quantitative_indicators_in_different_areas_leave_two_thirds_open() -> None:
    out = compute_verdict(new_outcomes({"tuition", "law_edu"}), ctx("new"))  # A-3 and B-1 fail
    assert {a["code"]: a["status"] for a in out.areas} == {"A": "pending", "B": "pending", "C": "pending"}
    assert out.verdict == "on_hold"


# ───────────── TC-15 대상 ─────────────
# 어학연수 키: course_type = language_program → 아직 사용 불가, 데이터에 영향 없음.

LANGUAGE_PROGRAM = "language_program"


def test_tc15_language_program_course_has_no_rules_and_cannot_be_calculated() -> None:
    seed = load_seed_rules()  # read afresh: the file itself, not the cached copy
    assert {r.course_type for r in seed} == {"degree"}  # the 2026 seed is 학위과정 only
    lp = seed_ruleset(track="monitoring", school_type="univ4", course_type=LANGUAGE_PROGRAM)
    assert not any(lp.candidates(r.indicator, variant=r.variant, param=r.param) for r in seed)
    with pytest.raises(RuleNotFound):
        calculate(sample.sample_data(), replace(sample.sample_ctx(), rules=lp))


def _snapshot(calc) -> dict:
    out = {"verdict": (calc.verdict.verdict, calc.verdict.counts)}
    for key, outcome in calc.outcomes.items():
        if outcome is not None:
            out[key] = [(v.status, v.ratio, v.judgment, v.cells, v.threshold) for v in (outcome.before, outcome.after)]
    return out


def test_tc15_language_program_rules_do_not_change_degree_results() -> None:
    # Future 어학연수 rows with other values sit in the same rule table; a degree school never reads them.
    seed = load_seed_rules()
    shifted = [replace(r, course_type=LANGUAGE_PROGRAM, rule_key=f"{r.rule_key}.lp",
                       value=None if r.value is None else r.value + 50) for r in seed]
    degree = sample.sample_ctx()
    mixed = replace(degree, rules=RuleSet(seed + shifted, track="monitoring", school_type="univ4",
                                          course_type="degree", year=2026))
    baseline = calculate(sample.sample_data(), degree)
    assert _snapshot(calculate(sample.sample_data(), mixed)) == _snapshot(baseline)
    assert mixed.rules.get("TUITION", variant="capital").value == Decimal(80)
    assert baseline.verdict.verdict == "pass"
