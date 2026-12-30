"""공인 언어능력 (WO-06): 신입 and 재학, 신규 C-2 / 모니터링 핵심4 / 실태조사 핵심4·5.

Form columns (both sheets, both stages) are pairs (학위과정, 학위과정(대학원)) in this order:
    TOPIK → n1/n2, English (영어트랙) → n3/n4, 영어권 → n5/n6, 기타 소명 → n7/n8, 유학생 수 → d1/d2.
신입 소명 전 has only the TOPIK and English pairs; 재학 소명 전 adds 영어권 (as in 공시 4-바-1). 소명 후 has all four.

Each student counts once (default 11): 영어트랙 students by an English test first, then TOPIK; 한국어 tracks by TOPIK
only. A score counts only if taken on or before the admission date (신입) or the 재학 basis date.

TOEFL iBT has two scales (WO-32): the 응시일 chooses the rule. Without a 응시일 the score itself does (up to 6 is the new
scale), and it counts with a warning. A score that does not fit the scale of its 응시일 is not counted and is flagged.

소명 (after): 신입 code ⑨ (영어권) → 영어권 pair, other codes → 기타; code ⑤ (어학연수기관 자체평가) is capped at
floor(cap% × (⑨+⑩)) students in student-number order (user decision 1). 재학: every code → 기타, no cap; code ②
(신입생 제외) removes a 신입 student from the population instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from ieqas.calc.common import (
    NOTE_NEEDS_EVIDENCE,
    NOTE_NO_EVIDENCE_SKIPPED,
    apply_rule,
    claims_summary,
    enrolled_on,
    evidence_rule,
    EvidenceRule,
    levels,
    missing_value,
)
from ieqas.calc.formulas import lang_ratio
from ieqas.calc.types import CalcContext, IndicatorValue, StudentIn
from ieqas.core.decimal_utils import floor_int, format_decimal, to_decimal
from ieqas.core.terms import months_before, normalize_term, term_start
from ieqas.core.topik import topik_grade
from ieqas.domain import (
    CEFR_ORDER,
    ENGLISH_TEST_LABELS,
    ENGLISH_TESTS,
    GRADE_LETTERS,
    EntryTrack,
    Indicator,
    ResultStatus,
    Stage,
    TestFamily,
)
from ieqas.rules.engine import Rule, RuleSet

TOPIK, ENGLISH, COUNTRY, OTHER = "topik", "english", "country", "other"
CATEGORIES = (TOPIK, ENGLISH, COUNTRY, OTHER)
DEGREE, GRAD = "degree", "grad"
COLUMNS = (DEGREE, GRAD)
BEFORE_CATEGORIES = {Indicator.LANG_NEW: (TOPIK, ENGLISH), Indicator.LANG_ENROLLED: (TOPIK, ENGLISH, COUNTRY)}
CLAIM_REJECTED = "rejected"
CATEGORY_KO = {TOPIK: "TOPIK", ENGLISH: "영어트랙 공인영어", COUNTRY: "영어권", OTHER: "기타 소명"}
# What happened to a student's 소명 (shown on the 소명 screen).
CLAIM_COUNTED = "counted"  # 소명 후 값에 반영
CLAIM_ALREADY_MET = "already_met"  # 이미 충족 (소명 불필요)
CLAIM_OVER_CAP = "over_cap"  # 자체평가 상한 초과
CLAIM_EXCLUDED_NEW = "excluded_new"  # 재학 ② 신입생 → 소명 후 분모에서 제외
CLAIM_NOT_NEW = "not_new"  # 재학 ② but not a 신입생
CLAIM_REQUIREMENT_NOT_MET = "requirement_not_met"  # 재학 ① 요건 미달
CLAIM_NOT_THIS_YEAR = "not_this_year"  # the 자체평가 code in a 평가연도 whose 상한 is 0 (WO-R5)
CLAIM_COMPLETION_OUT = "completion_out"  # 자체평가: 어학연수 수료일이 인정 기간 밖
CLAIM_NO_EVIDENCE = "no_evidence"  # 증빙이 없으면 반영하지 않는 설정에서 증빙 없음
CHECK_MET, CHECK_NOT_MET, CHECK_UNKNOWN = "met", "not_met", "unknown"
SCALE_MISMATCH = "점수 체계 확인 필요"


@dataclass(frozen=True)
class LanguageScoreIn:
    row_no: int
    student_no: str
    test_family: str
    score: Decimal | None = None
    grade: str | None = None
    test_date: date | None = None


@dataclass(frozen=True)
class LangClaimIn:
    student_no: str
    code: int
    status: str = "claimed"
    other_reason: str | None = None
    has_evidence: bool = False  # an attached file or the upload's 증빙 ID
    pretest_score: Decimal | None = None  # 사회통합프로그램 사전평가 점수, for the 사전평가 code only (WO-R4)
    completed_on: date | None = None  # 어학연수 수료일, for the 자체평가 code only


@dataclass(frozen=True)
class AttendanceIn:
    """Form (4): 출석률 (%) and 평균학점 (number, or a letter such as C+) for 재학 소명 ①."""

    student_no: str
    attendance_rate: Decimal | None = None
    gpa: Decimal | None = None
    gpa_letter: str | None = None


@dataclass
class LangStudentRow:
    student_no: str
    column: str
    met_by: str | None = None
    test: str | None = None
    test_date: date | None = None  # 성적취득일자 of the counted test (C-2 세부현황)
    below_test: str | None = None  # not met: the best score of the student's track, in time but too low
    below_date: date | None = None
    claim_code: int | None = None
    claim_reason: str | None = None  # 기타 소명사유
    counted_after: str | None = None
    in_after: bool = True
    notes: list[str] = field(default_factory=list)
    claim_status: str | None = None
    claim_evidence: bool = False
    needs_evidence: bool = False  # 증빙 필요 (WO-R1)
    candidate: bool = False  # 재학: meets ① 일정기준 but has no 소명 yet
    pretest_score: Decimal | None = None  # 사전평가 점수 of the 소명 (WO-R4)
    pretest_min: Decimal | None = None  # what this student needs
    pretest_below: bool = False  # 기준 미달: shown, the 소명 still counts
    scale_mismatch: int = 0  # iBT scores that do not fit the scale of their 응시일 (WO-32)
    undated: int = 0  # iBT scores without a 응시일, judged by their scale
    completed_on: date | None = None  # 어학연수 수료일 of a 자체평가 소명
    completion_check: str | None = None  # met | not_met (not counted) | unknown (확인 필요, still counted)


@dataclass
class LangOutcome:
    before: IndicatorValue
    after: IndicatorValue
    rows: list[LangStudentRow]


def cell_name(category: str, column: str) -> str:
    return f"n{CATEGORIES.index(category) * len(COLUMNS) + COLUMNS.index(column) + 1}"


# ───────────── populations ─────────────


def _column(student: StudentIn, ctx: CalcContext) -> str | None:
    for col in COLUMNS:
        if student.program_level in levels(ctx.rules, "LANG_POPULATION", col):
            return col
    return None


def is_new_student(student: StudentIn, ctx: CalcContext) -> bool:
    """신입 = 신입·편입 admitted in 2025-2 or 2026-1 (default 10)."""
    return (student.admission_kind in ctx.rules.items("LANG_NEW_ADMISSION_KINDS")
            and normalize_term(student.admission_term) in ctx.rules.items("LANG_NEW_TERMS"))


def new_population(students: dict[str, StudentIn], ctx: CalcContext) -> dict[str, str]:
    out = {}
    for s in sorted(students.values(), key=lambda s: s.student_no):
        col = _column(s, ctx)
        if col is not None and is_new_student(s, ctx):
            out[s.student_no] = col
    return out


def enrolled_population(students: dict[str, StudentIn], ctx: CalcContext) -> dict[str, str]:
    basis = ctx.rules.date("LANG_ENR_BASIS_DATE")
    out = {}
    for s in sorted(students.values(), key=lambda s: s.student_no):
        col = _column(s, ctx)
        if col is not None and enrolled_on(s, basis):
            out[s.student_no] = col
    return out


# ───────────── scores ─────────────


def _label(score: LanguageScoreIn) -> str:
    value = score.grade or format_decimal(score.score) or ""
    return f"{score.test_family} {value}".strip()


def topik_cut_scores(rules: RuleSet) -> dict[int, Decimal]:
    """TOPIK II 등급 → minimum points (rule TOPIK_LEVEL_SCORE)."""
    return {int(p): rules.number("TOPIK_LEVEL_SCORE", param=p) for p in rules.params("TOPIK_LEVEL_SCORE")}


def topik_level(score: LanguageScoreIn, rules: RuleSet) -> int | None:
    """The 급 of a TOPIK record: from the grade, else from the score (a small number is a 급, a larger one is
    TOPIK II points converted with the official cut scores)."""
    if score.grade:
        return topik_grade(score.grade)
    if score.score is None:
        return None
    cuts = topik_cut_scores(rules)
    if not cuts or score.score <= max(cuts):
        return int(score.score)
    reached = [level for level, cut in cuts.items() if score.score >= cut]
    return max(reached) if reached else None


def topik_points(score: LanguageScoreIn, rules: RuleSet) -> Decimal | None:
    """TOPIK II points of a record, when its score is points rather than a 급."""
    cuts = topik_cut_scores(rules)
    if score.score is None or not cuts or score.score <= max(cuts):
        return None
    return score.score


def english_scores(ctx: CalcContext) -> list[dict]:
    """The accepted English scores as the rules hold them, one row per test (and per 응시일 period), for the
    table on the language screens (WO-V6)."""
    out = []
    for family, label in ENGLISH_TEST_LABELS.items():
        params = _english_params(ctx, family)
        found = [r for p in params if (r := ctx.rules.find("LANG_EN_SCORE", variant=family, param=p)) is not None]
        for r in sorted(found, key=lambda r: r.valid_from or date.min):
            period = f"응시일 {r.valid_to.isoformat()}까지" if r.valid_to else (
                f"응시일 {r.valid_from.isoformat()}부터" if r.valid_from else "")
            out.append({"test": label, "minimum": r.threshold_text, "period": period})
    return out


def _english_params(ctx: CalcContext, family: str) -> list[str]:
    """NEW TEPS had two rules and a setting to choose one until 2026-12-28; a year closed before then still has them."""
    params = ctx.rules.params("LANG_EN_SCORE", variant=family)
    return [ctx.new_teps_basis] if family == TestFamily.NEW_TEPS and ctx.new_teps_basis in params else params


def _variant(student: StudentIn) -> str:
    return "arts" if student.entry_track == EntryTrack.KO_ARTS else "general"


class _Scorer:
    def __init__(self, ctx: CalcContext, indicator: str) -> None:
        self.ctx = ctx
        self.topik_indicator = "LANG_NEW_TOPIK_MIN" if indicator == Indicator.LANG_NEW else "LANG_ENR_TOPIK_MIN"

    def topik_rule(self, student: StudentIn) -> Rule:
        return self.ctx.rules.get(self.topik_indicator, variant=_variant(student))

    def scale_max(self, family: str, param: str) -> Rule | None:
        return self.ctx.rules.find("LANG_EN_SCALE_MAX", variant=family, param=param)

    def has_scales(self, family: str) -> bool:
        """The test has an old and a new scale this year, so a score without a 응시일 can still be placed."""
        params = self.ctx.rules.params("LANG_EN_SCORE", variant=family)
        return len(params) > 1 and any(self.scale_max(family, p) for p in params)

    def english_rule(self, score: LanguageScoreIn) -> Rule | None:
        family, on = score.test_family, score.test_date
        found = [r for p in _english_params(self.ctx, family)
                 if (r := self.ctx.rules.find("LANG_EN_SCORE", variant=family, param=p, on=on)) is not None]
        if on is None and self.has_scales(family):
            fits = self._scale_of(score)
            found = [r for r in found if r.param == fits]
        return found[0] if len(found) == 1 else None

    def _scale_of(self, score: LanguageScoreIn) -> str:
        """The param of the scale the size of the score belongs to: the one with a maximum it does not pass, else the
        one without a maximum."""
        params = self.ctx.rules.params("LANG_EN_SCORE", variant=score.test_family)
        limits = {p: self.scale_max(score.test_family, p) for p in params}
        within = [p for p, m in limits.items() if m is not None and score.score is not None and m.holds(score.score)]
        return (within or [p for p, m in limits.items() if m is None])[0]

    def wrong_scale(self, score: LanguageScoreIn) -> bool:
        if score.test_date is None or score.score is None or not self.has_scales(score.test_family):
            return False
        rule = self.english_rule(score)
        return rule is not None and rule.param != self._scale_of(score)

    def english_check(self, score: LanguageScoreIn) -> str | None:
        """None when the score meets the rule, else the reason it does not."""
        rule = self.english_rule(score)
        if rule is None:
            return "인정 기준이 없는 시험"
        if score.test_family == TestFamily.CEFR:
            grade = (score.grade or "").strip().upper()
            if grade in CEFR_ORDER and CEFR_ORDER.index(grade) >= CEFR_ORDER.index(rule.value_text):
                return None
            return f"{rule.threshold_text} 미달"
        if score.score is None:
            return "점수 누락"
        if self.wrong_scale(score):
            return f"{SCALE_MISMATCH} (응시일 {score.test_date.isoformat()}의 기준은 {rule.threshold_text})"
        return None if rule.holds(score.score) else f"{rule.threshold_text} 미달"

    def evaluate(self, student: StudentIn, scores: list[LanguageScoreIn], deadline: date | None,
                 row: LangStudentRow) -> None:
        english_track = student.entry_track == EntryTrack.ENGLISH
        if student.entry_track is None:
            row.notes.append("입학유형 누락: 한국어트랙(비예체능) 기준 적용")
        topik_rule = self.topik_rule(student)
        best: dict[str, LanguageScoreIn] = {}
        in_time: list[LanguageScoreIn] = []
        for sc in sorted(scores, key=lambda s: (s.test_date or date.max, s.row_no)):
            if sc.test_family == TestFamily.NONE:
                continue
            undated = sc.test_date is None and english_track and self.has_scales(sc.test_family)
            if sc.test_date is None and not undated:
                row.notes.append(f"{_label(sc)}: 성적취득일자 누락")
                continue
            if not undated and deadline is not None and sc.test_date > deadline:
                row.notes.append(f"{_label(sc)}: 취득일 {sc.test_date.isoformat()}이 기준일 {deadline.isoformat()} 이후")
                continue
            in_time.append(sc)
            if sc.test_family == TestFamily.TOPIK:
                level = topik_level(sc, self.ctx.rules)
                if level is not None and topik_rule.holds(level):
                    best.setdefault(TOPIK, sc)
                elif level is None:
                    row.notes.append(f"{_label(sc)}: TOPIK 등급(1~6급)을 읽을 수 없어 인정하지 않음")
                else:
                    row.notes.append(f"{_label(sc)}: {topik_rule.threshold_text} 미달")
            elif sc.test_family in ENGLISH_TESTS:
                if not english_track:
                    row.notes.append(f"{_label(sc)}: 한국어트랙은 TOPIK만 인정")
                    continue
                row.scale_mismatch += self.wrong_scale(sc)
                if undated:
                    row.undated += 1
                    row.notes.append(f"{_label(sc)}: 응시일이 없어 점수로 기준을 골랐습니다. 입학 전 응시인지 확인 필요")
                if (reason := self.english_check(sc)) is None:
                    best.setdefault(ENGLISH, sc)
                else:
                    row.notes.append(f"{_label(sc)}: {reason}")
            else:
                row.notes.append(f"{_label(sc)}: 시험 성적이 아닌 이수 실적은 소명 코드로 반영")
        for category in ((ENGLISH, TOPIK) if english_track else (TOPIK,)):
            if category in best:
                row.met_by, row.test = category, _label(best[category])
                row.test_date = best[category].test_date
                return
        topik = [s for s in in_time if s.test_family == TestFamily.TOPIK]
        english = [s for s in in_time if english_track and s.test_family in ENGLISH_TESTS]
        if english or topik:
            low = english[-1] if english else max(topik, key=lambda s: topik_level(s, self.ctx.rules) or 0)
            row.below_test, row.below_date = _label(low), low.test_date


# ───────────── stages ─────────────


def _value(indicator: str, stage: str, categories: tuple[str, ...], rows: list[LangStudentRow],
           counts_of, dens: dict[str, int], rule: Rule) -> IndicatorValue:
    cells: dict[str, int] = {}
    for category in categories:
        for col in COLUMNS:
            cells[cell_name(category, col)] = sum(1 for r in rows if counts_of(r) == category and r.column == col)
    cells["d1"], cells["d2"] = dens[DEGREE], dens[GRAD]
    nums = [v for k, v in cells.items() if k.startswith("n")]
    value = IndicatorValue(
        indicator=indicator, stage=stage, status=ResultStatus.OK, ratio=lang_ratio(nums, (dens[DEGREE], dens[GRAD])),
        numerator=sum(nums), denominator=dens[DEGREE] + dens[GRAD], threshold=rule.threshold_text, cells=cells,
        detail={"by_category": {c: sum(1 for r in rows if counts_of(r) == c) for c in categories}},
    )
    if value.ratio is None:
        value.status = ResultStatus.NOT_COMPUTABLE
        value.warnings.append("산출 불가: 대상 유학생이 없습니다")
    elif value.numerator > value.denominator:
        value.warnings.append("충족 학생 수가 유학생 수보다 많습니다")
    apply_rule(value, rule)
    return value


def _claims(claims: list[LangClaimIn], members: dict[str, str]) -> tuple[dict[str, LangClaimIn], list[str]]:
    chosen: dict[str, LangClaimIn] = {}
    warnings: list[str] = []
    outside = set()
    for c in claims:
        if c.status == CLAIM_REJECTED:
            continue
        if c.student_no not in members:
            outside.add(c.student_no)
            continue
        if c.student_no in chosen:
            warnings.append(f"{c.student_no}: 소명 코드가 여러 개입니다. 첫 번째 코드({chosen[c.student_no].code})만 반영")
            continue
        chosen[c.student_no] = c
    if outside:
        warnings.append(f"대상 명단에 없는 소명 {len(outside)}명은 반영하지 않았습니다: {', '.join(sorted(outside))}")
    return chosen, warnings


def _prepare(indicator: str, members: dict[str, str], students: dict[str, StudentIn], scores: list[LanguageScoreIn],
             ctx: CalcContext, deadline_of) -> list[LangStudentRow]:
    by_student: dict[str, list[LanguageScoreIn]] = {}
    for sc in scores:
        by_student.setdefault(sc.student_no, []).append(sc)
    scorer = _Scorer(ctx, indicator)
    rows = []
    for no, col in members.items():
        row = LangStudentRow(no, col)
        scorer.evaluate(students[no], by_student.get(no, []), deadline_of(students[no]), row)
        rows.append(row)
    return rows


def _missing(indicator: str, students: dict, scores: list, claims: list, rule: Rule) -> LangOutcome | None:
    if students and (scores or claims):
        return None
    msg = "학생 기본정보(양식 1) 업로드 필요" if not students else "공인언어능력(양식 2) 업로드 필요"
    return LangOutcome(missing_value(indicator, Stage.BEFORE, msg, rule.threshold_text),
                       missing_value(indicator, Stage.AFTER, msg, rule.threshold_text), [])


def compute_lang_new(students: dict[str, StudentIn], scores: list[LanguageScoreIn], claims: list[LangClaimIn],
                     ctx: CalcContext) -> LangOutcome:
    rules = ctx.rules
    if (absent := _missing(Indicator.LANG_NEW, students, scores, claims, rules.get("LANG_NEW"))) is not None:
        return absent
    members = new_population(students, ctx)
    rows = _prepare(Indicator.LANG_NEW, members, students, scores, ctx,
                    lambda s: s.admission_date or term_start(s.admission_term))
    rule = rules.get("LANG_NEW")

    roster = {col: sum(1 for c in members.values() if c == col) for col in COLUMNS}
    entered = {DEGREE: ctx.new_foreign_override_degree, GRAD: ctx.new_foreign_override_grad}
    # a column the school type does not have (일반 대학원 for 대학원대학, TC-13) ignores its entered count
    override = {col: entered[col] if levels(rules, "LANG_POPULATION", col) else None for col in COLUMNS}
    dens = {col: roster[col] if override[col] is None else override[col] for col in COLUMNS}
    override_warnings = [
        f"신입 유학생 수 직접 입력값({override[col]})이 명단 인원({roster[col]})과 다릅니다"
        f" ({'학위과정' if col == DEGREE else '학위과정(대학원)'})"
        for col in COLUMNS if override[col] is not None and override[col] != roster[col]
    ] + [
        f"신입 유학생 수 직접 입력값({entered[col]})은 이 학교 유형에 없는 컬럼이라 쓰지 않습니다 (학위과정(대학원))"
        for col in COLUMNS if entered[col] is not None and override[col] is None
    ]

    chosen, claim_warnings = _claims(claims, members)
    evidence = evidence_rule(rules, Indicator.LANG_NEW)
    country_code = int(rules.number("LANG_NEW_COUNTRY_CODE"))
    cap_code = int(rules.number("LANG_CAP_CODE"))
    cap_rule = rules.get("LANG_CAP")
    cap = floor_int(cap_rule.value * to_decimal(dens[DEGREE] + dens[GRAD]) / 100)
    capped = 0
    for row in rows:
        claim = chosen.get(row.student_no)
        if claim is not None:
            row.claim_code, row.claim_evidence, row.claim_reason = claim.code, claim.has_evidence, claim.other_reason
            _pretest(row, claim, students[row.student_no], Indicator.LANG_NEW, rules)
            _completion(row, claim, students[row.student_no], rules)
        if row.met_by is not None:
            row.counted_after = row.met_by
            if claim is not None:
                row.claim_status = CLAIM_ALREADY_MET
                row.notes.append(f"이미 충족: 소명 코드 {claim.code} 미반영")
            continue
        if claim is None or _blocked(row, claim, evidence):
            continue
        if row.completion_check == CHECK_NOT_MET:  # does not use up the 상한
            row.claim_status = CLAIM_COMPLETION_OUT
            continue
        if claim.code == cap_code:
            if cap_rule.value == 0:
                row.claim_status = CLAIM_NOT_THIS_YEAR
                row.notes.append(f"자체평가(코드 {cap_code})는 {rules.year} 평가에서 인정하지 않습니다")
                continue
            if capped >= cap:
                row.claim_status = CLAIM_OVER_CAP
                row.notes.append(f"자체평가(코드 {cap_code}) 상한 {cap}명 초과로 미반영")
                continue
            capped += 1
        if claim.code == country_code:
            row.counted_after = COUNTRY
            if not students[row.student_no].english_country:
                row.notes.append("영어권 소명이지만 학생 명단에 영어권 표시가 없습니다")
        else:
            row.counted_after = OTHER
        _counted(row, claim, evidence)

    before = _value(Indicator.LANG_NEW, Stage.BEFORE, BEFORE_CATEGORIES[Indicator.LANG_NEW], rows,
                    lambda r: r.met_by, dens, rule)
    after = _value(Indicator.LANG_NEW, Stage.AFTER, CATEGORIES, rows, lambda r: r.counted_after, dens, rule)
    over_cap = sum(1 for r in rows if r.claim_status == CLAIM_OVER_CAP)
    after.detail["cap"] = {"code": cap_code, "percent": format_decimal(cap_rule.value), "limit": cap, "used": capped,
                           "dropped": over_cap, "status": cap_rule.status}
    for value in (before, after):
        value.detail["roster"] = roster
        value.warnings.extend(override_warnings)
    after.warnings.extend(claim_warnings)
    after.warnings.extend(_scale_warnings(rows))
    after.warnings.extend(_pretest_warnings(rows))
    after.warnings.extend(_completion_warnings(rows))
    after.detail["claims"] = _summary(rows)
    if over_cap:
        after.warnings.append(f"자체평가(코드 {cap_code}) 소명 {over_cap}명이 상한({cap}명)을 넘어 반영하지 않았습니다")
    return LangOutcome(before, after, roster_order(rows, students))


def roster_order(rows: list[LangStudentRow], students: dict[str, StudentIn]) -> list[LangStudentRow]:
    """The form's 명단 order (WO-V4): 입학학기 (신입 only: the 재학 list has one term), 소명자 first, then 학번."""
    return sorted(rows, key=lambda r: (students[r.student_no].admission_term or "", r.claim_code is None, r.student_no))


def compute_lang_enrolled(students: dict[str, StudentIn], scores: list[LanguageScoreIn], claims: list[LangClaimIn],
                          ctx: CalcContext, attendance: dict[str, AttendanceIn] | None = None) -> LangOutcome:
    rules = ctx.rules
    if (absent := _missing(Indicator.LANG_ENROLLED, students, scores, claims, rules.get("LANG_ENR"))) is not None:
        return absent
    basis = rules.date("LANG_ENR_BASIS_DATE")
    members = enrolled_population(students, ctx)
    rows = _prepare(Indicator.LANG_ENROLLED, members, students, scores, ctx, lambda s: basis)
    rule = rules.get("LANG_ENR")
    for row in rows:
        s = students[row.student_no]
        if row.met_by is None and s.english_country and s.entry_track == EntryTrack.ENGLISH:
            row.met_by = COUNTRY

    chosen, claim_warnings = _claims(claims, members)
    evidence = evidence_rule(rules, Indicator.LANG_ENROLLED)
    exclude_code = int(rules.number("LANG_ENR_EXCLUDE_NEW_CODE"))
    claim1 = _Claim1(ctx, scores, attendance or {}, basis) if rules.has("LANG_ENR_CLAIM1_CODE") else None
    for row in rows:
        student = students[row.student_no]
        claim = chosen.get(row.student_no)
        if claim is None:
            if row.met_by is not None:
                row.counted_after = row.met_by
            elif claim1 is not None and claim1.check(student)[0] == CHECK_MET:
                row.candidate = True
                row.notes.append(f"소명 코드 {claim1.code} 가능: {'; '.join(claim1.check(student)[1])}")
            continue
        row.claim_code, row.claim_evidence, row.claim_reason = claim.code, claim.has_evidence, claim.other_reason
        _pretest(row, claim, student, Indicator.LANG_ENROLLED, rules)
        if claim.code == exclude_code:
            if is_new_student(student, ctx):
                if _blocked(row, claim, evidence):
                    row.counted_after = row.met_by
                    continue
                row.in_after = False
                row.claim_status = CLAIM_EXCLUDED_NEW
                _mark_evidence(row, claim, evidence)
                continue
            row.claim_status = CLAIM_NOT_NEW
            row.notes.append(f"신입생이 아니므로 코드 {exclude_code}(신입생 제외) 미반영")
            row.counted_after = row.met_by
            continue
        if row.met_by is not None:
            row.counted_after = row.met_by
            row.claim_status = CLAIM_ALREADY_MET
            row.notes.append(f"이미 충족: 소명 코드 {claim.code} 미반영")
            continue
        if _blocked(row, claim, evidence):
            continue
        if claim1 is not None and claim.code == claim1.code:
            result, reasons = claim1.check(student)
            if result == CHECK_NOT_MET:
                row.claim_status = CLAIM_REQUIREMENT_NOT_MET
                row.notes.append(f"코드 {claim1.code} 요건 미달: {'; '.join(reasons)}")
                continue
            if result == CHECK_UNKNOWN:
                row.notes.append(f"코드 {claim1.code} 요건 확인 불가 ({'; '.join(reasons)}): 증빙으로 확인 필요")
            else:
                row.notes.append(f"코드 {claim1.code} 요건 충족: {'; '.join(reasons)}")
        row.counted_after = OTHER
        _counted(row, claim, evidence)

    def dens_of(selected: list[LangStudentRow]) -> dict[str, int]:
        return {col: sum(1 for r in selected if r.column == col) for col in COLUMNS}

    after_rows = [r for r in rows if r.in_after]
    before = _value(Indicator.LANG_ENROLLED, Stage.BEFORE, BEFORE_CATEGORIES[Indicator.LANG_ENROLLED], rows,
                    lambda r: r.met_by, dens_of(rows), rule)
    after = _value(Indicator.LANG_ENROLLED, Stage.AFTER, CATEGORIES, after_rows, lambda r: r.counted_after,
                   dens_of(after_rows), rule)
    before.detail["basis_date"] = after.detail["basis_date"] = basis.isoformat()
    after.detail["excluded_new"] = [r.student_no for r in rows if not r.in_after]
    after.detail["claims"] = _summary(rows)
    after.detail["claim1_candidates"] = [r.student_no for r in rows if r.candidate]
    after.warnings.extend(claim_warnings)
    after.warnings.extend(_scale_warnings(rows))
    after.warnings.extend(_pretest_warnings(rows))
    return LangOutcome(before, after, sorted(rows, key=lambda r: (r.claim_code is None, r.student_no)))


# ───────────── 소명 helpers ─────────────


def pretest_code(indicator: str, rules: RuleSet) -> int | None:
    """The 소명 code that takes a 사전평가 점수 (WO-R4), or None when the rules have none."""
    name = "LANG_NEW_PRETEST_CODE" if indicator == Indicator.LANG_NEW else "LANG_ENR_PRETEST_CODE"
    return int(rules.number(name)) if rules.has(name) else None


def pretest_rule(indicator: str, student: StudentIn, rules: RuleSet) -> Rule | None:
    name = "LANG_NEW_PRETEST_MIN" if indicator == Indicator.LANG_NEW else "LANG_ENR_PRETEST_MIN"
    return rules.find(name, variant=_variant(student))


def _pretest(row: LangStudentRow, claim: LangClaimIn, student: StudentIn, indicator: str, rules: RuleSet) -> None:
    """Compare the 사전평가 점수 with the school's minimum. Below it the row says so; nothing else changes. No score
    is fine: the same code also covers a completed 사회통합프로그램 level."""
    if claim.pretest_score is None or claim.code != pretest_code(indicator, rules):
        return
    rule = pretest_rule(indicator, student, rules)
    if rule is None:
        return
    row.pretest_score, row.pretest_min = claim.pretest_score, rule.value
    if not rule.holds(claim.pretest_score):
        row.pretest_below = True
        row.notes.append(f"사전평가 {format_decimal(claim.pretest_score)}점: 기준 미달 ({rule.threshold_text})")


def _scale_warnings(rows: list[LangStudentRow]) -> list[str]:
    wrong, undated = sum(r.scale_mismatch for r in rows), sum(r.undated for r in rows)
    return ([f"{SCALE_MISMATCH} {wrong}건: TOEFL iBT 응시일과 점수 체계가 맞지 않아 반영하지 않았습니다"] if wrong else []) + (
        [f"응시일이 없는 TOEFL iBT {undated}건은 점수로 기준을 골랐습니다. 입학 전 응시인지 확인하세요"] if undated else [])


def _pretest_warnings(rows: list[LangStudentRow]) -> list[str]:
    below = sum(1 for r in rows if r.pretest_below)
    return [f"사전평가 점수가 기준에 못 미치는 소명이 {below}명 있습니다. 증빙을 확인하세요"] if below else []


def completion_code(indicator: str, rules: RuleSet) -> int | None:
    """The 소명 code that takes an 어학연수 수료일 (신입 자체평가), or None."""
    if indicator != Indicator.LANG_NEW or not rules.has("LANG_CAP_COMPLETION_MONTHS"):
        return None
    return int(rules.number("LANG_CAP_CODE"))


def completion_window(student: StudentIn, rules: RuleSet) -> tuple[date, date] | None:
    """When the 어학연수 must have been completed: up to two years before 입학일, 입학일 included unless the rule says not."""
    admitted = student.admission_date or term_start(student.admission_term)
    if admitted is None:
        return None
    same_day = not rules.has("LANG_CAP_COMPLETION_SAME_DAY") or rules.text("LANG_CAP_COMPLETION_SAME_DAY") == "Y"
    return (months_before(admitted, int(rules.number("LANG_CAP_COMPLETION_MONTHS"))),
            admitted if same_day else admitted - timedelta(days=1))


def _completion(row: LangStudentRow, claim: LangClaimIn, student: StudentIn, rules: RuleSet) -> None:
    if claim.code != completion_code(Indicator.LANG_NEW, rules):
        return
    row.completed_on, window = claim.completed_on, completion_window(student, rules)
    if claim.completed_on is None or window is None:
        row.completion_check = CHECK_UNKNOWN
        row.notes.append("어학연수 수료일 확인 필요")
        return
    start, end = window
    if start <= claim.completed_on <= end:
        row.completion_check = CHECK_MET
        return
    row.completion_check = CHECK_NOT_MET
    why = "입학일 당일 또는 이후 수료" if claim.completed_on > end else "입학일 직전 2년보다 이전 수료"
    row.notes.append(f"어학연수 수료일 {claim.completed_on.isoformat()}: {why}라서 인정하지 않습니다 "
                     f"(인정 기간 {start.isoformat()} ~ {end.isoformat()})")


def completion_unknown(rows: list[LangStudentRow]) -> int:
    """Counted 자체평가 소명 without a 수료일."""
    return sum(1 for r in rows if r.completion_check == CHECK_UNKNOWN and r.claim_status == CLAIM_COUNTED)


def _completion_warnings(rows: list[LangStudentRow]) -> list[str]:
    unknown = completion_unknown(rows)
    out = sum(1 for r in rows if r.claim_status == CLAIM_COMPLETION_OUT)
    return ([f"어학연수 수료일이 없는 소명 {unknown}명: 확인 필요 (소명 입력에서 수료일을 적으세요)"] if unknown else []) + (
        [f"어학연수 수료일이 인정 기간 밖인 소명 {out}명은 반영하지 않았습니다"] if out else [])


def _blocked(row: LangStudentRow, claim: LangClaimIn, evidence: EvidenceRule) -> bool:
    """True (and noted) when the setting keeps a 소명 without 증빙 out."""
    if evidence.blocks(claim.code, claim.has_evidence):
        row.claim_status = CLAIM_NO_EVIDENCE
        row.needs_evidence = True
        row.notes.append(NOTE_NO_EVIDENCE_SKIPPED)
        return True
    return False


def _counted(row: LangStudentRow, claim: LangClaimIn, evidence: EvidenceRule) -> None:
    row.claim_status = CLAIM_COUNTED
    _mark_evidence(row, claim, evidence)


def _mark_evidence(row: LangStudentRow, claim: LangClaimIn, evidence: EvidenceRule) -> None:
    if evidence.missing(claim.code, claim.has_evidence):
        row.needs_evidence = True
        row.notes.append(NOTE_NEEDS_EVIDENCE)


def _summary(rows: list[LangStudentRow]) -> dict:
    with_claim = [r for r in rows if r.claim_code is not None]
    counted = [r for r in with_claim if r.claim_status in (CLAIM_COUNTED, CLAIM_EXCLUDED_NEW)]
    return claims_summary(len(with_claim), len(counted), sum(1 for r in with_claim if r.needs_evidence))


class _Claim1:
    """재학 소명 ① 일정기준 충족: TOPIK II points ≥ score_pct% of the required 급's cut score, 출석 ≥ attendance%,
    평균학점 ≥ gpa (rule LANG_ENR_CLAIM1). Data from form (2) 점수 and form (4)."""

    def __init__(self, ctx: CalcContext, scores: list[LanguageScoreIn], attendance: dict[str, AttendanceIn],
                 basis: date) -> None:
        self.ctx, self.attendance, self.basis = ctx, attendance, basis
        rules = ctx.rules
        self.code = int(rules.number("LANG_ENR_CLAIM1_CODE"))
        self.score_pct = rules.get("LANG_ENR_CLAIM1", param="score_pct")
        self.attendance_rule = rules.get("LANG_ENR_CLAIM1", param="attendance")
        self.gpa_rule = rules.get("LANG_ENR_CLAIM1", param="gpa")
        self.cuts = topik_cut_scores(rules)
        self.scorer = _Scorer(ctx, Indicator.LANG_ENROLLED)
        self.points: dict[str, list[Decimal]] = {}
        for sc in scores:
            if sc.test_family != TestFamily.TOPIK or (sc.test_date is not None and sc.test_date > basis):
                continue
            if (pts := topik_points(sc, rules)) is not None:
                self.points.setdefault(sc.student_no, []).append(pts)
        self._cache: dict[str, tuple[str, list[str]]] = {}

    def check(self, student: StudentIn) -> tuple[str, list[str]]:
        if student.student_no not in self._cache:
            self._cache[student.student_no] = self._check(student)
        return self._cache[student.student_no]

    def _check(self, student: StudentIn) -> tuple[str, list[str]]:
        failed: list[str] = []
        unknown: list[str] = []
        passed: list[str] = []
        level = int(self.scorer.topik_rule(student).value)
        cut = self.cuts.get(level)
        points = self.points.get(student.student_no)
        if cut is None:
            unknown.append(f"TOPIK {level}급 기준 점수 없음")
        elif not points:
            unknown.append("TOPIK 점수 없음 (양식 2 점수 열)")
        else:
            need = cut * self.score_pct.value / 100
            best = max(points)
            text = f"TOPIK {format_decimal(best)}점 (기준 {format_decimal(need)}점 = {level}급 {format_decimal(cut)}점의 " \
                   f"{format_decimal(self.score_pct.value)}%)"
            (passed if self.score_pct.holds(best * 100 / cut) else failed).append(text)
        record = self.attendance.get(student.student_no)
        rate = record.attendance_rate if record else None
        if rate is None:
            unknown.append("출석률 없음 (양식 4)")
        else:
            (passed if self.attendance_rule.holds(rate) else failed).append(
                f"출석 {format_decimal(rate)}% (기준 {self.attendance_rule.threshold_text})")
        letter = (record.gpa_letter or "").strip().upper() if record else ""
        if letter:
            minimum = (self.gpa_rule.value_text or "").strip().upper()
            ok = letter in GRADE_LETTERS and minimum in GRADE_LETTERS and \
                GRADE_LETTERS.index(letter) >= GRADE_LETTERS.index(minimum)
            (passed if ok else failed).append(f"평균학점 {letter} (기준 {minimum} 이상)")
        elif record is not None and record.gpa is not None:
            (passed if self.gpa_rule.holds(record.gpa) else failed).append(
                f"평균학점 {format_decimal(record.gpa)} (기준 {self.gpa_rule.threshold_text})")
        else:
            unknown.append("평균학점 없음 (양식 4)")
        if failed:
            return CHECK_NOT_MET, failed
        if unknown:
            return CHECK_UNKNOWN, unknown
        return CHECK_MET, passed
