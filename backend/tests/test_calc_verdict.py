"""WO-11 종합 판정 — 모니터링·실태조사, 신규 (판정 보류 / 불합격 후보), 단순동영상.

The WO §9 acceptance cases (TC-10~12) are in test_tc_wo.py; see docs/ieqas-test-cases.md.
"""

from dataclasses import dataclass
from decimal import Decimal

import pytest

from ieqas.calc.types import IndicatorValue
from ieqas.calc.verdict import compute_verdict
from ieqas.calc.video30 import compute_video30
from tests.builders import ctx

MET, NOT_MET, POOR, NOT_POOR = "met", "not_met", "poor", "not_poor"


@dataclass
class Out:
    before: IndicatorValue
    after: IndicatorValue


def o(indicator: str, judgment: str | None, *, before: str | None = None, status: str | None = None,
      ratio: str = "50") -> Out:
    status = status or ("ok" if judgment else "missing_input")
    after = IndicatorValue(indicator, "after", status, ratio=Decimal(ratio), judgment=judgment)
    first = IndicatorValue(indicator, "before", status, ratio=Decimal(ratio), judgment=before or judgment)
    return Out(first, after)


def monitoring(**overrides) -> dict:
    base = {"illegal_stay": MET, "dropout": MET, "tuition": MET, "law_edu": MET, "lang_new": MET,
            "lang_enrolled": MET}
    base.update(overrides)
    return {k: o(k, v) for k, v in base.items()}


def survey(**overrides) -> dict:
    base = {"illegal_stay": NOT_POOR, "tuition": NOT_POOR, "law_edu": NOT_POOR, "video30": NOT_POOR,
            "lang_new": NOT_POOR, "lang_enrolled": NOT_POOR}
    base.update(overrides)
    return {k: o(k, v) for k, v in base.items()}


# ───────────── 모니터링 ─────────────


@pytest.mark.parametrize(
    ("overrides", "verdict"),
    [({}, "pass"), ({"tuition": NOT_MET}, "pass"), ({"tuition": NOT_MET, "law_edu": NOT_MET}, "fail"),
     ({"lang_enrolled": NOT_MET}, "pass"), ({"lang_enrolled": NOT_MET, "dropout": NOT_MET}, "fail"),
     ({"illegal_stay": NOT_MET}, "fail"), ({"dropout": None}, "pass"),
     ({"dropout": None, "tuition": NOT_MET}, "incomplete"), ({"dropout": None, "tuition": None}, "incomplete"),
     ({"dropout": None, "tuition": NOT_MET, "law_edu": NOT_MET}, "fail")],
)
def test_verdict_monitoring(overrides: dict, verdict: str) -> None:
    out = compute_verdict(monitoring(**overrides), ctx("monitoring"))
    assert out.verdict == verdict


def test_verdict_monitoring_language_needs_both_and_uses_after_values() -> None:
    outcomes = monitoring()
    outcomes["lang_enrolled"] = o("lang_enrolled", MET, before=NOT_MET)  # 충족 (소명 후)
    out = compute_verdict(outcomes, ctx("monitoring"))
    assert out.counts == {"good": 4, "missing": 0, "required": 3, "of": 4}
    assert out.label == "인증 유지 요건 충족 (예상)"
    language = next(i for i in out.items if i.key == "language")
    assert language.state == "good"
    enrolled = next(i for i in out.items if i.key == "lang_enrolled")
    assert (enrolled.judgment, enrolled.before, enrolled.after) == ("met", "50", "50")
    assert enrolled.before_judgment == "not_met"  # the screen marks it 충족 (소명 후)
    assert next(i for i in out.items if i.key == "tuition").before_judgment == "met"


def test_verdict_missing_input_message() -> None:
    out = compute_verdict(monitoring(dropout=None, tuition=None), ctx("monitoring"))
    assert out.label.startswith("확정 불가")
    assert "확정 불가 지표: 중도탈락률, 등록금 부담률" in out.warnings


# ───────────── 실태조사 ─────────────


@pytest.mark.parametrize(
    ("overrides", "verdict"),
    [({}, "not_designated"), ({"tuition": POOR, "law_edu": POOR}, "not_designated"),
     ({"tuition": POOR, "law_edu": POOR, "video30": POOR}, "designated"),
     ({"lang_new": POOR, "lang_enrolled": POOR, "law_edu": POOR}, "designated"),
     ({"illegal_stay": POOR}, "designated"), ({"video30": None}, "not_designated"),
     ({"video30": None, "tuition": POOR}, "not_designated"),
     ({"video30": None, "tuition": POOR, "law_edu": POOR}, "incomplete"),
     ({"video30": None, "tuition": POOR, "law_edu": POOR, "lang_new": POOR}, "designated")],
)
def test_verdict_survey(overrides: dict, verdict: str) -> None:
    out = compute_verdict(survey(**overrides), ctx("survey"))
    assert out.verdict == verdict


def test_verdict_survey_counts_and_label() -> None:
    out = compute_verdict(survey(tuition=POOR, law_edu=POOR, video30=POOR), ctx("survey"))
    assert out.counts == {"poor": 3, "missing": 0, "threshold": 3, "of": 5}
    assert out.label == "비자심사 강화대학 지정 대상 (예상)"


# ───────────── 신규 ─────────────


def _new(**overrides) -> dict:
    base = {"illegal_stay": MET, "tuition": MET, "law_edu": MET, "dropout": MET, "lang_new": MET,
            "lang_enrolled": MET}
    base.update(overrides)
    return {k: o(k, v) for k, v in base.items()}


def test_new_track_is_on_hold_with_area_status() -> None:
    out = compute_verdict(_new(), ctx("new"))
    assert out.verdict == "on_hold"
    assert out.label == "판정 보류: 정성 지표 입력 후 위원회 심의"
    areas = {a["code"]: a for a in out.areas}
    assert {c: (a["good"], a["open"], a["required"], a["of"], a["status"]) for c, a in areas.items()} == {
        "A": (1, 2, 2, 3, "pending"), "B": (1, 2, 2, 3, "pending"), "C": (1, 2, 2, 3, "pending")}
    c2 = next(s for s in areas["C"]["subs"] if s["code"] == "C-2")
    assert c2["state"] == "pending"  # 신입·재학 met, 졸업요건 규정 awaits qualitative input


def test_new_track_language_fails_when_a_quantitative_condition_fails() -> None:
    out = compute_verdict(_new(lang_new=NOT_MET, dropout=NOT_MET), ctx("new"))
    area_c = next(a for a in out.areas if a["code"] == "C")
    assert (area_c["good"], area_c["open"], area_c["status"]) == (0, 1, "not_met")
    assert "정량 지표만으로 이미 2/3를 채울 수 없는 영역이 있습니다" in out.warnings
    assert out.verdict == "fail_candidate"  # TC-12
    assert out.label.startswith("불합격 후보")


def test_new_track_grad_only_univ4_excludes_tuition_from_area_a() -> None:
    outcomes = _new()
    outcomes["tuition"] = o("tuition", None, status="excluded")
    out = compute_verdict(outcomes, ctx("new", "univ4"))
    area_a = next(a for a in out.areas if a["code"] == "A")
    assert (area_a["required"], area_a["of"], area_a["status"]) == (2, 2, "pending")
    assert "입력 필요" not in " ".join(out.warnings)


def test_new_track_basic_requirement_warning() -> None:
    out = compute_verdict(_new(illegal_stay=NOT_MET), ctx("new"))
    assert out.verdict == "on_hold"
    assert any("기본요건" in w for w in out.warnings)


def test_video30_input() -> None:
    assert compute_video30(ctx("monitoring")) is None
    missing = compute_video30(ctx("survey"))
    assert missing.after.status == "missing_input" and missing.after.judgment is None
    yes = compute_video30(ctx("survey", video30_rule_exists=True), "학칙 제40조")
    assert (yes.before.judgment, yes.after.judgment) == ("not_poor", "not_poor")
    assert yes.after.detail["checklist"] == ["30% 이하", "90% 이상", "학년 이수학점 30% 또는 학기당 1과목"]
    assert compute_video30(ctx("survey", video30_rule_exists=False)).after.judgment == "poor"
