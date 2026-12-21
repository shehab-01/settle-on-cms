"""단순동영상 수업 30% 규정 마련 여부 (실태조사 핵심3; minimal Y/N input moved into P0, default 4).

The school answers Y/N (form cell B6) and may paste the rule text (C6). No rule → 부실. The rule's content
requirements (30% cap, 90% compliance, graduate-course limit) are shown as a checklist; checking the text itself is
qualitative (WO-12, P1). There is no 소명, so 소명 전 = 소명 후.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from ieqas.calc.types import CalcContext, IndicatorValue
from ieqas.domain import Indicator, Judgment, ResultStatus, Stage

ANSWER_YES, ANSWER_NO = "Y", "N"


@dataclass
class Video30Outcome:
    before: IndicatorValue
    after: IndicatorValue


def compute_video30(ctx: CalcContext, rule_text: str | None = None) -> Video30Outcome | None:
    """None when the track has no 단순동영상 indicator (신규·모니터링)."""
    rules = ctx.rules
    rule = rules.find("VIDEO30_RULE")
    if rule is None:
        return None
    checklist = [r.threshold_text for r in (rules.find("VIDEO30_CAP"), rules.find("VIDEO30_COMPLIANCE")) if r]
    if (grad := rules.find("VIDEO30_GRAD")) is not None:
        checklist.append(grad.value_text or "")
    value = IndicatorValue(Indicator.VIDEO30, Stage.BEFORE, ResultStatus.OK, threshold="규정 마련 (Y)",
                           detail={"checklist": checklist, "rule_text": rule_text})
    if ctx.video30_rule_exists is None:
        value.status = ResultStatus.MISSING_INPUT
        value.warnings.append("단순동영상 수업 30% 규정 마련 여부(Y/N)를 입력하세요")
    else:
        answer = ANSWER_YES if ctx.video30_rule_exists else ANSWER_NO
        value.detail["answer"] = answer
        # A pass-type rule inside 실태조사: failing it is 부실.
        value.judgment = Judgment.NOT_POOR if rule.holds(answer) else Judgment.POOR
        if ctx.video30_rule_exists and not rule_text:
            value.warnings.append("규정 원문(조항)을 입력하면 보고서와 대조하기 쉽습니다")
    return Video30Outcome(value, replace(value, stage=Stage.AFTER, warnings=list(value.warnings),
                                         detail=dict(value.detail)))
