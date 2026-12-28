"""미입력 → 확정 불가 (WO-18, X-03, TC-20).

A required item left blank is 미입력. An indicator with 미입력 items that could change it is neither 충족 nor
미충족 but 확정 불가: its value is still worked out from what is there (shown as 잠정), its judgment is left
empty, and the verdict treats it as open. The items are listed so the school can fill them in (보완 입력);
the next calculation then judges it.

An item counts only where it matters: a student already outside an indicator's population, or a tuition
row already excluded for another reason, does not hold the indicator back.

Fields are named by their form column keys (``ieqas.uploads.forms``), so a screen can edit them with the
same parsers as the upload.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass

from ieqas.calc.common import enrolled_on, levels
from ieqas.calc.language import COLUMNS as LANG_COLUMNS
from ieqas.calc.types import CalcContext, IndicatorValue, StudentIn
from ieqas.core.terms import normalize_term
from ieqas.domain import EnrollmentStatus, Indicator, ResultStatus
from ieqas.settings import MISSING_ITEMS_KEPT

FORM_STUDENTS, FORM_TUITION, FORM_LAW_PROGRAMS, FORM_DOMESTIC = "1", "6", "9", "10"

FIELD_LABELS = {
    # form (1)
    "program_level": "과정구분",
    "admission_kind": "입학구분",
    "admission_term": "입학학기",
    "entry_track": "입학유형",
    "enrollment_status": "학적상태",
    "status_changed_on": "학적변동일",
    # form (6)
    "billed_amount": "등록금 고지액",
    "refunded": "환불여부",
    "payment_method": "납부방식",
    "returned_on": "복학일",
    "scholarship_type": "장학금 구분",
    "scholarship_confirmed": "장학금 지급확정",
    "scholarship_settled": "결산서 반영",
    # form (9)
    "edu_date": "교육일자",
    "minutes": "교육시간",
    # form (10)
    "semester": "내국인 집계 (학기)",
}

# Form (6) blanks the calculation reads one way until they are filled in: 완납, 환불 없음, and not counted for the
# three 장학금 items (revision 9). The screens say "빈칸 N건이 기본값으로 처리됨".
READ_BY_DEFAULT = frozenset({"payment_method", "refunded", "scholarship_type", "scholarship_confirmed",
                             "scholarship_settled"})


@dataclass(frozen=True)
class MissingItem:
    source: str  # form number: "1", "6", "9", "10"
    field: str  # form column key
    student_no: str | None = None
    semester: str | None = None
    program_id: str | None = None
    row_no: int | None = None

    @property
    def label(self) -> str:
        return FIELD_LABELS.get(self.field, self.field)

    def as_dict(self) -> dict:
        return {**asdict(self), "label": self.label}


def student_gaps(student: StudentIn) -> set[str]:
    """Form (1) required items left blank. 학적변동일 is required when the 학적 is not 재학."""
    gaps = {k for k in ("program_level", "admission_kind", "admission_term", "entry_track") if not getattr(student, k)}
    if not student.enrollment_status:
        gaps.add("enrollment_status")
    elif student.enrollment_status != EnrollmentStatus.ENROLLED and student.status_changed_on is None:
        gaps.add("status_changed_on")
    return gaps


def _could_be_in(student: StudentIn, population: frozenset[str]) -> bool:
    return not student.program_level or student.program_level in population


def _status_unknown(gaps: set[str]) -> bool:
    return bool(gaps & {"enrollment_status", "status_changed_on"})


def _items(student: StudentIn, fields: set[str]) -> list[MissingItem]:
    return [MissingItem(FORM_STUDENTS, f, student_no=student.student_no) for f in sorted(fields)]


def _lang_population(ctx: CalcContext) -> frozenset[str]:
    return frozenset().union(*(levels(ctx.rules, "LANG_POPULATION", c) for c in LANG_COLUMNS))


def lang_new_missing(students: dict[str, StudentIn], ctx: CalcContext) -> list[MissingItem]:
    """신입 = 신입·편입 admitted in the 신입 terms, in a language population (WO-06)."""
    rules = ctx.rules
    population = _lang_population(ctx)
    kinds, terms = set(rules.items("LANG_NEW_ADMISSION_KINDS")), set(rules.items("LANG_NEW_TERMS"))
    out = []
    for s in students.values():
        gaps = student_gaps(s) & {"program_level", "admission_kind", "admission_term", "entry_track"}
        if not gaps or not _could_be_in(s, population):
            continue
        if (s.admission_kind and s.admission_kind not in kinds) or (
                s.admission_term and normalize_term(s.admission_term) not in terms):
            continue  # known not to be 신입
        out += _items(s, gaps)
    return out


def lang_enrolled_missing(students: dict[str, StudentIn], ctx: CalcContext) -> list[MissingItem]:
    rules = ctx.rules
    population = _lang_population(ctx)
    basis = rules.date("LANG_ENR_BASIS_DATE")
    out = []
    for s in students.values():
        gaps = student_gaps(s) & {"program_level", "entry_track", "enrollment_status", "status_changed_on"}
        if not gaps or not _could_be_in(s, population):
            continue
        if not _status_unknown(gaps) and not enrolled_on(s, basis):
            continue  # known not to be 재학 on the basis date
        out += _items(s, gaps)
    return out


def law_missing(students: dict[str, StudentIn], ctx: CalcContext) -> list[MissingItem]:
    """① 모수: students 재학 on the basis date (by the school's 기준일 option) in the law population."""
    population = levels(ctx.rules, "LAW_POPULATION")
    basis = ctx.rules.date("LAW_PERIOD", variant=ctx.law_basis_option, param="basis_date")
    out = []
    for s in students.values():
        gaps = student_gaps(s) & {"program_level", "enrollment_status", "status_changed_on"}
        if not gaps or not _could_be_in(s, population):
            continue
        if not _status_unknown(gaps) and not enrolled_on(s, basis):
            continue
        out += _items(s, gaps)
    return out


def summary(items: list[MissingItem]) -> dict:
    """What is stored with a result and shown next to 확정 불가: counts per item and the first items."""
    counts = Counter((i.source, i.field) for i in items)
    return {
        "count": len(items),
        "defaulted": sum(i.source == FORM_TUITION and i.field in READ_BY_DEFAULT for i in items),
        "fields": [{"source": src, "field": f, "label": FIELD_LABELS.get(f, f), "count": n}
                   for (src, f), n in sorted(counts.items())],
        "items": [i.as_dict() for i in items[:MISSING_ITEMS_KEPT]],
    }


def mark_missing(value: IndicatorValue, items: list[MissingItem]) -> None:
    """확정 불가: keep the 잠정 value, drop the judgment, list what is missing."""
    if not items or value.status == ResultStatus.EXCLUDED:
        return
    value.status = ResultStatus.MISSING_INPUT
    value.judgment = None
    value.margin = None
    value.detail["missing"] = summary(items)
    fields = ", ".join(f"{f['label']} {f['count']}건" for f in value.detail["missing"]["fields"])
    value.warnings.append(f"확정 불가: 미입력 {len(items)}건 ({fields}). 보완 입력 후 다시 계산됩니다")
    if value.ratio is not None:
        value.detail["provisional"] = True


def apply(outcome, items: list[MissingItem]) -> None:
    """Both stages of an outcome (소명 전·후 come from the same rows)."""
    if outcome is None:
        return
    for value in (outcome.before, outcome.after):
        mark_missing(value, items)


INDICATORS_WITH_STUDENTS = (Indicator.TUITION, Indicator.LAW_EDU, Indicator.LANG_NEW, Indicator.LANG_ENROLLED)
