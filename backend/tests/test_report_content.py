"""What the 정량지표 보고서 says (work order v1.1, WO-22~28; ieqas/reports): the values of the indicators, the texts of the
rules and the 소명. test_report_hwpx.py checks the file itself. No database.
"""

from __future__ import annotations

import dataclasses
import re
from datetime import date
from decimal import Decimal

import pytest

from ieqas.calc.dropout import DropoutClaimIn, DropoutDisclosureIn
from ieqas.calc.law_edu import LawAttendanceIn, LawProgramIn
from ieqas.calc.types import IndicatorValue
from ieqas.domain import Indicator, ResultStatus
from ieqas.pipeline import calculate
from ieqas.reports.content import (
    ROSTER_NOTE,
    TRACKS,
    Report,
    claim_sentence,
    file_name,
    formula_text,
    rule_text,
    shown_values,
)
from ieqas.rules.loader import load_seed_cell_map, seed_ruleset, seed_years
from tests.ieqas_sample import sample_ctx, sample_data
from tests.report_files import form_names, lines, report, section, tables, texts


def test_the_file_name_has_safe_characters_only() -> None:
    assert file_name(report(draft=True)) == "대학교_2026_모니터링_정량지표_보고서_초안.hwpx"
    assert file_name(report("survey", school='한국(서울)/"A"  대학교')) == "한국 서울 A 대학교_2026_실태조사_정량지표_보고서.hwpx"
    assert file_name(report(school="??")).startswith("대학_2026_")
    assert len(file_name(report(school="가" * 200))) < 120
    assert file_name(report("new")) == "대학교_2026_신규인증_보고서.hwpx"
    assert file_name(report("new", unfinished=True)) == "대학교_2026_신규인증_보고서_초안.hwpx"


@pytest.mark.parametrize("track", TRACKS)
def test_the_contents_name_the_indicators_of_the_track(track) -> None:
    whole, body = lines(section(report(track))), lines(section(report(track, cover=False)))
    if track == "new":  # by chapter
        assert [x[0] for x in whole if re.match(r"[ⅠⅡⅢ]\. ", x)] == list("ⅠⅡⅢ")
    listed, headings = ([x[:2] for x in part if re.match(r"\d\. ", x)] for part in (whole[:-len(body)], body))
    assert listed == headings and len(listed) == {"new": 9, "monitoring": 4, "survey": 5}[track]


# ───────────── the rules' texts (R-10) ─────────────


def test_the_criteria_follow_the_rules() -> None:
    rules = sample_ctx("monitoring").rules
    before = texts(report())
    assert before.count("40% 이상") == 2 and "70~80% 이상" in before and "[4년제/대학원대]6~8% 미만" in before
    changed = [dataclasses.replace(r, value=Decimal("42.5")) if r.indicator == "LANG_NEW" else
               dataclasses.replace(r, value_text="(새 산식)") if (r.indicator, r.variant) == ("REPORT_FORMULA", "dropout")
               else r for r in rules.rules]
    after = texts(report(rules=dataclasses.replace(rules, rules=changed, _cache={})))
    assert "42.5% 이상" in after and after.count("40% 이상") == 1
    assert after.count("(새 산식)") == 2 and "(①/②)*100" not in after


def test_other_years_and_school_types() -> None:
    for year in seed_years():
        for school_type in ("univ4", "college", "grad_univ"):
            for track in TRACKS:
                rules = seed_ruleset(track=track, school_type=school_type, year=year)
                text = texts(report(track, rules=rules, year=year, campus="branch"))
                assert {"univ4": "대학", "college": "전문대학", "grad_univ": "대학원대학"}[school_type] in text.split("\n")
                assert "분교" in text.split("\n") and "본교" in text and "${" not in text and str(year) in text
    old = texts(report("survey", rules=seed_ruleset(track="survey", school_type="univ4", year=2025), year=2025))
    assert "10% 미만" in old and "TOEFL 530 이상 또는" in old and "IBT 59 이상" in old and "(2024/2)" in old


def test_a_rule_the_report_needs_is_not_left_out_silently() -> None:
    rules = sample_ctx("monitoring").rules
    with pytest.raises(LookupError):
        rule_text(rules, {"indicator": "NO_SUCH_RULE"})
    # a year closed before the 산식 rules existed
    old = dataclasses.replace(rules, rules=[r for r in rules.rules if r.indicator != "REPORT_FORMULA"], _cache={})
    assert formula_text(old, "lang_new.before") == "{(①+②+③+④)/(⑤+⑥)}*100"


# ───────────── the values (R-06) ─────────────


def test_the_cells_are_in_the_order_of_the_official_workbook() -> None:
    """①~⑩: the 02 workbook's cells from left to right (form_cell_map) are the report's from left to right."""
    def column(cell: str) -> int:
        letters = re.match(r"[A-Z]+", cell).group()
        return sum((ord(c) - 64) * 26 ** i for i, c in enumerate(reversed(letters)))

    for track in TRACKS:
        official: dict[tuple, list] = {}
        for r in load_seed_cell_map(2026):
            if r["track"] == track and r["indicator"] in ("tuition", "lang_new", "lang_enrolled") and re.fullmatch(
                    r"[b-g]|[nd]\d", r["field"]):
                official.setdefault((r["indicator"], r["stage"]), []).append((column(r["cell"]), r["field"]))
        shown: dict[tuple, list] = {}
        for name in form_names(track):
            indicator, _, rest = name.partition(".")
            stage, _, field = rest.partition(".")
            if stage in ("before", "after") and field and indicator != "dropout":
                shown.setdefault((indicator, stage), []).append(field)
        assert shown.keys() == official.keys() and len(shown) == 6
        for key, names in shown.items():
            assert names == [f for _, f in sorted(official[key])] + ["ratio"], (track, key)


def value(status=ResultStatus.OK, ratio=None, indicator=Indicator.TUITION, **cells) -> IndicatorValue:
    return IndicatorValue(indicator, "before", status, ratio=ratio and Decimal(ratio), cells=cells)


def test_blank_zero_and_not_computable_are_told_apart() -> None:
    assert shown_values(value(ratio="87.5", b=1200, d=0)) == {"b": "1,200", "d": "0", "ratio": "87.50"}
    assert shown_values(value(ResultStatus.NOT_COMPUTABLE, b=0, c=0)) == {"b": "0", "c": "0", "ratio": "-"}
    assert shown_values(value(ResultStatus.EXCLUDED, b=0)) == {}
    assert shown_values(value(ResultStatus.MISSING_INPUT, b=0)) == {}
    assert shown_values(value(ResultStatus.MISSING_INPUT, ratio="87.97", b=3)) == {"b": "3", "ratio": "87.97"}  # 확정 불가
    nobody = value(ResultStatus.NOT_COMPUTABLE, indicator=Indicator.LANG_NEW, n1=0, d1=0, d2=0)
    assert shown_values(nobody) == {}  # a school without 신입: the cells stay, empty


def value_rows(track, outcomes) -> list[list[str]]:
    """The texts of every table's last row."""
    found = [t for t in tables(section(report(track, outcomes, cover=False))) if t]
    return [[text for (row, _), text in sorted(t.items()) if row == max(t)[0]] for t in found]


def test_both_stages_are_in_the_tables() -> None:
    data = sample_data()
    data.dropout = DropoutDisclosureIn(1360, 1, None, None)
    for no in ("S09",):
        data.students[no] = dataclasses.replace(data.students[no], enrollment_status="자퇴",
                                                status_changed_on=date(2025, 6, 1))
    data.claims_dropout = [DropoutClaimIn("S09", 1, "2025-1", None, True)]
    data.tuition = [dataclasses.replace(t, is_claim=t.row_no == 1, claim_reason=1 if t.row_no == 1 else None,
                                        billed_amount=5_000_000 if t.row_no == 1 else t.billed_amount)
                    for t in data.tuition]
    calc = calculate(data, sample_ctx("monitoring"))
    rows = value_rows("monitoring", calc.outcomes)
    assert ["1", "1,360", "0.07"] in rows and ["0", "1,360", "0.00"] in rows
    tuition = [r for r in rows if len(r) == 7 and r[3] == "2,000"]
    assert [r[0] for r in tuition] == ["8", "9"]  # S09 left
    for stage, row in zip(("before", "after"), tuition, strict=True):
        assert row[-1] == f"{getattr(calc.outcomes['tuition'], stage).ratio:.2f}"


def law(programs: int, attendance: list[tuple[int, int]], **claims):
    """``attendance``: (student, program)."""
    data = sample_data()
    data.law_programs = [LawProgramIn(f"P{i}", f"교육{i}", date(2025, 5, i), 60, True, "폭력예방")
                         for i in range(1, programs + 1)]
    data.law_attendance = [LawAttendanceIn(n, f"S{s:02d}", f"P{p}", True, **claims.get(f"S{s:02d}", {}))
                           for n, (s, p) in enumerate(attendance, 1)]
    return calculate(data, sample_ctx("survey")).outcomes


def law_rows(outcomes, track="survey") -> list[list[str]]:
    """Six columns; a cell under one that goes down over several rows is empty."""
    [table] = [t for t in tables(section(report(track, outcomes))) if t.get((0, 1)) == "교육프로그램"]
    return [[table.get((r, c), "") for c in range(6)] for r in range(1, max(table)[0] + 1)]


def test_the_law_table_has_a_row_per_program_and_counts_a_student_once() -> None:
    rows = law_rows(law(3, [(4, 1), (5, 1), (5, 2), (6, 2), (6, 3)]))
    assert [r[1] for r in rows] == ["교육1", "교육2", "교육3", "소계"] and rows[0][2] == "폭력예방"
    assert [r[4] for r in rows[:3]] == ["2 (B)", "1 (C)", "0 (D)"] and rows[3][4] == "3 (E=B+C+D)"
    assert (rows[0][3], rows[0][5]) == ("6 (A)", "50.00\nF=(E/A)×100")
    two = law_rows(law(2, [(4, 1), (5, 2)]), "monitoring")
    assert [r[4] for r in two[:2]] == ["1 (B)", "1 (C)"] and (two[2][4], two[0][5]) == ("2 (D=B+C)", "33.33\nE=(D/A)×100")
    one = law_rows(law(1, [(4, 1)]))  # the sample's two rows stay
    assert [r[4] for r in one[:2]] == ["1 (B)", "C"] and one[1][1:3] == ["", ""] and one[2][4] == "1 (D=B+C)"
    none = law_rows({})
    assert [r[4] for r in none[:2]] == ["B", "C"] and (none[2][4], none[0][3], none[0][5]) == ("D=B+C", "A", "E=(D/A)×100")


# ───────────── 소명 내용 (WO-27) ─────────────


def test_the_claims_are_counted_by_reason_without_names() -> None:
    data = sample_data()
    marks = {1: (1, None), 2: (1, None), 3: (4, "환율  차이\n확인")}
    data.tuition = [dataclasses.replace(t, is_claim=True, claim_reason=marks[t.row_no][0], claim_memo=marks[t.row_no][1])
                    if t.row_no in marks else t for t in data.tuition]
    outcome = calculate(data, sample_ctx("monitoring")).outcomes["tuition"]
    sentence = claim_sentence("tuition", outcome)
    assert sentence == f"기준일 이후 납부 2명, 기타 1명(환율 차이 확인) {ROSTER_NOTE}"
    found = lines(section(report(outcomes={"tuition": outcome})))
    assert found[found.index(sentence) - 1].startswith("- 소명 내용 (선택)")
    assert claim_sentence("tuition", calculate(sample_data(), sample_ctx()).outcomes["tuition"]) == ""


def test_a_law_claim_says_what_it_changes_because_there_is_no_second_table() -> None:
    outcomes = law(1, [(4, 1), (5, 1)], S05={"is_claim": True, "claim_reason": 1, "claim_evidence": True})
    assert claim_sentence("law_edu", outcomes["law_edu"]) == (
        f"입학 전 이수 1명. 소명 반영 시 참여학생수 1명 → 2명, 이수율 16.67% → 33.33% {ROSTER_NOTE}")
    rows = law_rows(outcomes)
    assert rows[0][4] == "1 (B)" and rows[0][5].startswith("16.67")  # 소명 전 값


def test_dropout_and_language_claims() -> None:
    data = sample_data()
    data.dropout = DropoutDisclosureIn(100, 3, None, None)
    for no in ("S07", "S08", "S09"):
        data.students[no] = dataclasses.replace(data.students[no], enrollment_status="자퇴",
                                                status_changed_on=date(2025, 6, 1))
    data.claims_dropout = [DropoutClaimIn("S07", 1, "2025-1", None, True), DropoutClaimIn("S08", 1, "2025-1", None, True),
                           DropoutClaimIn("S09", 2, "2025-1", None, True)]
    calc = calculate(data, sample_ctx("monitoring"))
    assert claim_sentence("dropout", calc.outcomes["dropout"]) == f"2학기 미만 수료자 2명, 편입·재입학 1명 {ROSTER_NOTE}"
    data = sample_data()
    data.scores = [s for s in data.scores if s.student_no not in ("S08", "S09")]
    data.claims_enrolled = [type(data.claims_new[0])(no, code, other_reason=why, has_evidence=True)
                            for no, code, why in (("S08", 9, "해외 파견"), ("S09", 5, None))]
    calc = calculate(data, sample_ctx("monitoring"))
    assert claim_sentence("lang_enrolled", calc.outcomes["lang_enrolled"]) == (
        f"⑤ 국내 학교 졸업 1명, ⑨ 기타 1명(해외 파견) {ROSTER_NOTE}")
    language = report("new", calc.outcomes)
    assert Report(language).field("claims.language") == f"(재학) ⑤ 국내 학교 졸업 1명, ⑨ 기타 1명(해외 파견) {ROSTER_NOTE}"
    for track in TRACKS[1:]:  # 신입 has no 소명 내용 line of its own
        assert "claims.lang_enrolled" in form_names(track) and "claims.lang_new" not in form_names(track)
