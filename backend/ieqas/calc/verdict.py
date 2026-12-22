"""종합 판정 (WO-11), from the 소명 후 judgments (user decision 4).

모니터링: 기본요건(불법체류) + 핵심 4개(중도탈락·등록금·법령·언어) 중 VERDICT_CORE_MIN개; 언어 = 신입·재학 모두 충족.
실태조사: 불법체류 부실, or VERDICT_POOR_MIN of 5 (등록금·법령·단순동영상·언어 신입·언어 재학) 부실 → 비자심사 강화.
신규: "판정 보류" until qualitative inputs exist; each area shows its quantitative status against VERDICT_AREA_MIN
(A without tuition when only graduate students: grad_only_a), and C-2 needs VERDICT_LANG_CONDITIONS conditions.
An area that can no longer reach VERDICT_AREA_MIN even if every open sub-indicator turns out good makes the
school a "불합격 후보" (TC-12: 영역 2/3 미달).

Missing inputs give "incomplete" only when they could still change the outcome.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Protocol

from ieqas.calc.common import is_good
from ieqas.calc.types import CalcContext, IndicatorValue
from ieqas.core.decimal_utils import format_decimal
from ieqas.domain import Indicator, ResultStatus, Track
from ieqas.rules.engine import Rule

GOOD, BAD, MISSING, EXCLUDED, PENDING = "good", "bad", "missing", "excluded", "pending"
PASS, FAIL, DESIGNATED, NOT_DESIGNATED, ON_HOLD, FAIL_CANDIDATE, INCOMPLETE = (
    "pass", "fail", "designated", "not_designated", "on_hold", "fail_candidate", "incomplete")

LABELS = {
    Indicator.ILLEGAL_STAY: "불법체류율", Indicator.DROPOUT: "중도탈락률", Indicator.TUITION: "등록금 부담률",
    Indicator.LAW_EDU: "법령교육 이수율", Indicator.LANG_NEW: "언어능력 · 신입",
    Indicator.LANG_ENROLLED: "언어능력 · 재학", Indicator.VIDEO30: "단순동영상 30% 규정",
}
VERDICT_LABELS = {
    (Track.MONITORING, PASS): "인증 유지 요건 충족 (예상)",
    (Track.MONITORING, FAIL): "인증 유지 요건 미충족 (예상)",
    (Track.SURVEY, DESIGNATED): "비자심사 강화대학 지정 대상 (예상)",
    (Track.SURVEY, NOT_DESIGNATED): "비자심사 강화 기준 미해당 (예상)",
    (Track.NEW, ON_HOLD): "판정 보류: 정성 지표 입력 후 위원회 심의",
    (Track.NEW, FAIL_CANDIDATE): "불합격 후보: 하위 지표 2/3를 채울 수 없는 평가영역이 있습니다 (예상)",
}
INCOMPLETE_LABEL = "확정 불가: 미입력 항목이 남은 지표가 있습니다 (보완 입력 후 다시 계산)"  # WO-18

# 신규 평가영역 (01 보고서 목차). None = qualitative sub-indicator (Phase 1-B).
NEW_AREAS = (
    ("A", "전략 및 선발", (("A-1", "국제화 사업계획 및 인프라", None), ("A-2", "학생 선발 및 입학 적절성", None),
                       ("A-3", LABELS[Indicator.TUITION], Indicator.TUITION))),
    ("B", "유학생 지원", (("B-1", LABELS[Indicator.LAW_EDU], Indicator.LAW_EDU), ("B-2", "외국인 유학생 학업지원", None),
                      ("B-3", "외국인 유학생 생활 및 진로지원", None))),
    ("C", "유학생 관리 및 성과", (("C-1", LABELS[Indicator.DROPOUT], Indicator.DROPOUT),
                           ("C-2", "유학생 공인 언어능력", "language"), ("C-3", "유학생 만족도 및 관리", None))),
)


class Staged(Protocol):
    before: IndicatorValue
    after: IndicatorValue


@dataclass
class VerdictItem:
    key: str
    label: str
    state: str
    judgment: str | None = None
    before: str | None = None
    after: str | None = None
    threshold: str | None = None
    notes: list[str] = field(default_factory=list)
    margin: str | None = None
    unit: str | None = None
    before_judgment: str | None = None  # so the screen can say a standard was met only after 소명


@dataclass
class VerdictOut:
    track: str
    verdict: str
    label: str
    basic: VerdictItem
    items: list[VerdictItem]
    counts: dict
    areas: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    claims: dict = field(default_factory=dict)  # 소명 counts: total, counted, pending (증빙 대기) per indicator

    def as_detail(self) -> dict:
        return asdict(self)


def _fmt(value: IndicatorValue) -> str | None:
    return format_decimal(value.ratio) if value.ratio is not None else None


def _item(key: str, outcome: Staged | None) -> VerdictItem:
    label = LABELS.get(key, key)
    if outcome is None:
        return VerdictItem(key, label, MISSING, notes=["산출 결과 없음"])
    after = outcome.after
    if after.status == ResultStatus.EXCLUDED:
        state = EXCLUDED
    elif after.judgment is None:
        state = MISSING
    else:
        state = GOOD if is_good(after.judgment) else BAD
    return VerdictItem(key, label, state, after.judgment, _fmt(outcome.before), _fmt(after), after.threshold,
                       list(after.warnings), format_decimal(after.margin) if after.margin is not None else None,
                       after.unit, outcome.before.judgment)


def _combine(key: str, label: str, parts: list[VerdictItem], rule: Rule | None = None) -> VerdictItem:
    """All parts must be good. With ``rule``, pending parts (qualitative) count as open conditions."""
    good = sum(1 for p in parts if p.state == GOOD)
    open_ = sum(1 for p in parts if p.state in (MISSING, PENDING))
    if any(p.state == BAD for p in parts):
        state = BAD
    elif open_ == 0:
        state = GOOD
    else:
        state = MISSING if all(p.state != PENDING for p in parts) else PENDING
    if rule is not None and state != BAD:
        state = GOOD if rule.holds(good) else (BAD if not rule.holds(good + open_) else state)
    return VerdictItem(key, label, state, notes=[f"{p.label}: {p.state}" for p in parts])


def _decide(good_or_bad_holds, reached: int, open_: int) -> str:
    """'yes' if the rule already holds, 'no' if it cannot hold any more, else 'open'."""
    if good_or_bad_holds(reached):
        return "yes"
    return "open" if good_or_bad_holds(reached + open_) else "no"


def compute_verdict(outcomes: dict[str, Staged | None], ctx: CalcContext) -> VerdictOut:
    out = _compute(outcomes, ctx)
    by_indicator = {key: o.after.detail["claims"] for key, o in outcomes.items()
                    if o is not None and "claims" in o.after.detail}
    out.claims = {
        "total": sum(c["total"] for c in by_indicator.values()),
        "counted": sum(c["counted"] for c in by_indicator.values()),
        "pending": sum(c["pending"] for c in by_indicator.values()),
        "by_indicator": by_indicator,
    }
    return out


def _compute(outcomes: dict[str, Staged | None], ctx: CalcContext) -> VerdictOut:
    rules = ctx.rules
    basic = _item(Indicator.ILLEGAL_STAY, outcomes.get(Indicator.ILLEGAL_STAY))
    lang_parts = [_item(Indicator.LANG_NEW, outcomes.get(Indicator.LANG_NEW)),
                  _item(Indicator.LANG_ENROLLED, outcomes.get(Indicator.LANG_ENROLLED))]

    if ctx.track == Track.MONITORING:
        singles = [_item(k, outcomes.get(k)) for k in (Indicator.DROPOUT, Indicator.TUITION, Indicator.LAW_EDU)]
        language = _combine("language", "언어능력 (신입·재학 모두)", lang_parts)
        core = [*singles, language]
        need = rules.get("VERDICT_CORE_MIN")
        good = sum(1 for i in core if i.state == GOOD)
        open_ = sum(1 for i in core if i.state == MISSING)
        reach = _decide(need.holds, good, open_)
        if basic.state == BAD or reach == "no":
            verdict = FAIL
        elif basic.state == GOOD and reach == "yes":
            verdict = PASS
        else:
            verdict = INCOMPLETE
        items = [*singles, *lang_parts, language]
        counts = {"good": good, "missing": open_, "required": int(need.value), "of": len(core)}
        return _out(ctx.track, verdict, basic, items, counts)

    if ctx.track == Track.SURVEY:
        core = [_item(k, outcomes.get(k)) for k in (Indicator.TUITION, Indicator.LAW_EDU, Indicator.VIDEO30)]
        core += lang_parts
        need = rules.get("VERDICT_POOR_MIN")
        poor = sum(1 for i in core if i.state == BAD)
        open_ = sum(1 for i in core if i.state == MISSING)
        reach = _decide(need.holds, poor, open_)
        if basic.state == BAD or reach == "yes":
            verdict = DESIGNATED
        elif basic.state == GOOD and reach == "no":
            verdict = NOT_DESIGNATED
        else:
            verdict = INCOMPLETE
        counts = {"poor": poor, "missing": open_, "threshold": int(need.value), "of": len(core)}
        return _out(ctx.track, verdict, basic, core, counts)

    # 신규인증
    singles = [_item(k, outcomes.get(k)) for k in (Indicator.TUITION, Indicator.LAW_EDU, Indicator.DROPOUT)]
    quantitative = {i.key: i for i in singles}
    graduation_rule = VerdictItem("graduation_rule", "졸업요건 언어능력 학교 규정", PENDING, notes=["정성 입력 (Phase 1-B)"])
    quantitative["language"] = _combine("language", "유학생 공인 언어능력 (3조건)", [*lang_parts, graduation_rule],
                                        rules.get("VERDICT_LANG_CONDITIONS"))
    areas = []
    for code, name, subs in NEW_AREAS:
        sub_items = []
        for sub_code, sub_name, key in subs:
            item = (VerdictItem(sub_code, sub_name, PENDING, notes=["정성 지표"]) if key is None
                    else quantitative[key])
            sub_items.append((sub_code, sub_name, item))
        excluded = any(i.state == EXCLUDED for *_, i in sub_items)
        need = rules.get("VERDICT_AREA_MIN", variant="grad_only_a" if excluded else "")
        counted = [i for *_, i in sub_items if i.state != EXCLUDED]
        good = sum(1 for i in counted if i.state == GOOD)
        open_ = sum(1 for i in counted if i.state in (MISSING, PENDING))
        reach = _decide(need.holds, good, open_)
        areas.append({
            "code": code, "name": name, "required": int(need.value), "of": len(counted), "good": good, "open": open_,
            "status": {"yes": "met", "no": "not_met", "open": "pending"}[reach],
            "subs": [{"code": c, "name": n, **asdict(i)} for c, n, i in sub_items],
        })
    items = [*singles, *lang_parts, quantitative["language"]]
    not_met = sum(1 for a in areas if a["status"] == "not_met")
    out = _out(ctx.track, FAIL_CANDIDATE if not_met else ON_HOLD, basic, items, {"areas_not_met": not_met})
    out.areas = areas
    if basic.state == BAD:
        out.warnings.append("기본요건(불법체류율, 참고용)을 충족하지 못한 것으로 보입니다")
    if not_met:
        out.warnings.append("정량 지표만으로 이미 2/3를 채울 수 없는 영역이 있습니다")
    return out


def _out(track: str, verdict: str, basic: VerdictItem, items: list[VerdictItem], counts: dict) -> VerdictOut:
    label = INCOMPLETE_LABEL if verdict == INCOMPLETE else VERDICT_LABELS[(track, verdict)]
    out = VerdictOut(track, verdict, label, basic, items, counts)
    missing = [i.label for i in [basic, *items] if i.state == MISSING]
    if missing:
        out.warnings.append(f"확정 불가 지표: {', '.join(missing)}")
    return out
