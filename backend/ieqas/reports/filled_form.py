"""별첨1 with SettleOn's values (WO-31): what goes into which cell of the 재단's 02 workbook.

The value cells (소명 전, 소명 후, 대학 검토 값) are those of ``ieqas/tools/form_fill.py``; here come the 기준일 choice, the
cover's 대학명, the results of the 재단's formulas and the 세부현황 명단. The 명단 are the lists of ``appendix.py``, so their
연번 are the numbers of the 증빙 files. The 정성 sheets of the 신규인증 (A-1, B-2, B-3) get what was typed on 정성 실적 자료
(``ieqas/qualitative/tables.py``). 실태조사 sheet 3 (단순 동영상 30% 규정) stays blank: the staff write it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from ieqas.calc.formulas import law_rate, lang_ratio, tuition_ratio
from ieqas.calc.types import CalcContext, StudentIn
from ieqas.core.terms import normalize_term, term_label, term_of
from ieqas.domain import ENGLISH_TEST_LABELS, EntryTrack, Indicator, ProgramLevel, Stage
from ieqas.reports.appendix import Entry
from ieqas.qualitative import tables
from ieqas.reports.content import CIRCLED
from ieqas.rules.loader import load_table_cells
from ieqas.tools.form_fill import cell_map, outcome_cells, shift_row

Value = str | int | Decimal | date | bool | None
Cells = dict[tuple[str, str], Value]

COVER = ("표지", "E18")  # 대학명
BASIS_OPTIONS = {"option1": "선택1", "option2": "선택2"}
CLAIMANT = "소명자"  # the word the form asks for in 비고
GRADUATE = {ProgramLevel.MASTER, ProgramLevel.DOCTOR, ProgramLevel.INTEGRATED, ProgramLevel.PRO_TECH_MASTER}
GRADUATE_DEPT = "대학원"  # the form: 석사 과정의 경우 "대학원"이라 기재
NO_TEST = "미취득"
HOUR = 60
ENTRY_TRACKS = {EntryTrack.KO_GENERAL: "1.한국어트랙-비예체능계열", EntryTrack.KO_ARTS: "2.한국어트랙-예체능계열",
                EntryTrack.ENGLISH: "3.영어트랙"}  # the form's dropdown
DROPOUT_REASONS = {1: "1. 2학기 미만 수료자", 2: "2.편입·재입학", 3: "3.기타"}  # the form's dropdown


@dataclass
class Roster:
    """A 세부현황 명단: ``rows`` go under the example row (or on ``first`` when the sheet has no example)."""

    indicator: str
    sheet: str
    first: int
    columns: str  # the form's columns, in order
    rows: list[tuple[Value, ...]] = field(default_factory=list)


@dataclass
class FilledForm:
    cells: Cells
    results: Cells  # what the 재단's formulas give for these cells
    rosters: list[Roster]
    warnings: list[str]
    formulas: dict[tuple[str, str], str] = field(default_factory=dict)  # changed by the rows added in a table
    amounts: set[tuple[str, str]] = field(default_factory=set)  # cells shown with commas
    inserted: list[tables.Inserted] = field(default_factory=list)  # done first; the places above are those after it


def _term(term: str | None) -> str | None:
    term = normalize_term(term)
    return term_label(term) if term else None


def _student_no(no: str) -> str | int:
    """A number, as in the form's example, unless that would change it (a letter, a leading 0)."""
    return int(no) if no.isascii() and no.isdigit() and len(no) <= 15 and str(int(no)) == no else no


def _note(entry: Entry, extra: str | None = None) -> str | None:
    claim = f"{CLAIMANT}: {entry.reason}" if entry.claim and entry.reason else CLAIMANT if entry.claim else None
    return " / ".join(t for t in (claim, " ".join((extra or "").split())) if t) or None


def _department(student) -> str | None:
    if student.program_level in GRADUATE:
        return GRADUATE_DEPT
    return "/".join(t for t in (student.field_group, student.department) if t) or None


def _test(text: str | None) -> str:
    """"TOEFL_IBT 88" → "TOEFL (iBT) 88", "TOPIK 5" → "TOPIK 5급"."""
    if not text:
        return NO_TEST
    if re.fullmatch(r"TOPIK [1-6]", text):
        return f"{text}급"
    family, _, score = text.partition(" ")
    return f"{ENGLISH_TEST_LABELS.get(family, family)} {score}".strip()


def _tuition(entries: list[Entry], data, ctx: CalcContext) -> list[tuple]:
    notes = {r.row_no: r.note for r in data.tuition}
    out = []
    for e in entries:
        r = e.row
        cutoff = ctx.rules.date("TUITION_BASIS_DATE", variant=ctx.tuition_basis_option, param=r.semester)
        paid = r.scholarship_paid_date if r.counted_scholarship else None
        late = paid is not None and paid > cutoff  # the form asks for the 지연사유 in 비고
        out.append((e.seq, _term(r.semester), data.students[r.student_no].name, _student_no(r.student_no),
                    r.billed_amount, r.paid_date, r.counted_scholarship, paid, _note(e, notes.get(r.row_no) if late else None)))
    return out


def _law(entries: list[Entry], data, outcome) -> list[tuple]:
    programs = {p.program_id: p for p in outcome.programs}
    out = []
    for e in entries:
        r, s = e.row, data.students[e.student_no]
        p = programs.get(r.program_id)
        program = (p.name, p.edu_date, p.topic or None, "Y" if p.topic_required_included else "N",
                   "Y" if p.minutes >= HOUR else "N") if p else (r.claim_label, None, None, None, None)
        out.append((e.seq, s.name, _department(s), _student_no(e.student_no), _term(term_of(p.edu_date)) if p else None,
                    *program, _note(e) if p else CLAIMANT))  # without a 교육 its column says the reason
    return out


def _language(key: str, entries: list[Entry], data, ctx: CalcContext) -> list[tuple]:
    enrolled = key == Indicator.LANG_ENROLLED
    basis_term = _term(term_of(ctx.rules.date("LANG_ENR_BASIS_DATE"))) if enrolled else None
    out = []
    for e in entries:
        r, s = e.row, data.students[e.student_no]
        out.append((e.seq, basis_term or _term(s.admission_term), s.name, s.nationality or None, _department(s),
                    _student_no(e.student_no), *((s.enrollment_status,) if enrolled else ()),
                    ENTRY_TRACKS.get(s.entry_track), r.test_date if r.test else r.below_date, _test(r.test or r.below_test),
                    f"{CLAIMANT} {CIRCLED[r.claim_code - 1]}" if e.claim else None, (r.claim_reason or None) if e.claim else None))
    return out


def _dropout(entries: list[Entry], data) -> list[tuple]:
    out = []
    for e in entries:
        s = data.students.get(e.student_no) or StudentIn(e.student_no)  # may have left before the roster was made
        out.append((e.seq, _term(e.row.term), s.name or None, s.nationality or None, s.department or None,
                    _student_no(e.student_no), DROPOUT_REASONS.get(e.row.code), e.row.other_reason or None))
    return out


COLUMNS = {Indicator.DROPOUT: "BCDEFGHI", Indicator.TUITION: "BCDEFGHIJ", Indicator.LAW_EDU: "BCDEFGHIJKL",
           Indicator.LANG_NEW: "BCDEFGHIJKL", Indicator.LANG_ENROLLED: "BCDEFGHIJKLM"}


def roster_first(track: str, key: str, year: int) -> tuple[str, int]:
    """(sheet, first row of the school's own list). 중도탈락 has no 예시 row."""
    sheet, cells = cell_map(track, year)[key]
    return sheet, int(cells["roster.example_row"]) + (key != Indicator.DROPOUT)


def rosters(track: str, year: int, lists: dict[str, list[Entry]], outcomes: dict, data, ctx: CalcContext) -> list[Roster]:
    out = []
    for key, entries in lists.items():
        if key == Indicator.TUITION:
            rows = _tuition(entries, data, ctx)
        elif key == Indicator.LAW_EDU:
            rows = _law(entries, data, outcomes[key])
        elif key == Indicator.DROPOUT:
            rows = _dropout(entries, data)
        else:
            rows = _language(key, entries, data, ctx)
        sheet, first = roster_first(track, key, year)
        out.append(Roster(key, sheet, first, COLUMNS[key], rows))
    return out


def formula_results(track: str, year: int, cells: Cells) -> Cells:
    """The cached results of the 자동 계산, 소계 and TRUE 여부 cells, so the file reads right before Excel recalculates it."""
    out: Cells = {}
    for key, (sheet, at) in cell_map(track, year).items():
        def number(name: str, sheet=sheet, at=at):
            return cells.get((sheet, at[name])) or 0

        for stage in (Stage.BEFORE, Stage.AFTER):
            if f"{stage}.auto" not in at:
                continue
            if key == Indicator.TUITION:
                auto = tuition_ratio(*(number(f"{stage}.{c}") for c in "bcdefg"))
            elif key == Indicator.LAW_EDU:
                first, last = (int(re.sub(r"\D", "", at[f"{stage}.program_{n}"])) for n in ("first", "last"))
                total = sum(cells.get((sheet, shift_row(at[f"{stage}.program_first"], i))) or 0
                            for i in range(last - first + 1))
                out[(sheet, at[f"{stage}.sum"])] = total
                auto = law_rate(number(f"{stage}.enrolled"), total)
            else:
                counted = [number(n) for n in at if re.fullmatch(rf"{stage}\.n\d", n)]
                auto = lang_ratio(counted, [number(f"{stage}.d1"), number(f"{stage}.d2")])
            if auto is not None:  # else the form's own #DIV/0! stays
                out[(sheet, at[f"{stage}.auto"])] = auto
                out[(sheet, at[f"{stage}.check"])] = auto == cells.get((sheet, at[f"{stage}.review"]))
    return out


def filled_form(track: str, year: int, school: str, lists: dict[str, list[Entry]], outcomes: dict, data,
                ctx: CalcContext, typed: dict[str, tuple[dict, tables.Rule]] | None = None) -> FilledForm:
    """``typed``: 별첨1 표 입력 of the 신규인증, by 정성 지표."""
    shown = {k: v for k, v in outcomes.items() if k != Indicator.VIDEO30}
    cells, warnings = outcome_cells(track, shown, year=year)
    at = cell_map(track, year)
    if Indicator.DROPOUT in at and not lists.get(Indicator.DROPOUT):  # 정보공시와 최종 제출값이 같을 경우 작성하지 않음
        sheet, names = at[Indicator.DROPOUT]
        for name in ("dropped", "enrolled", "rate"):
            cells.pop((sheet, names[f"after.{name}"]), None)
    for key, option in ((Indicator.TUITION, ctx.tuition_basis_option), (Indicator.LAW_EDU, ctx.law_basis_option)):
        sheet, names = at[key]
        cells[(sheet, names["input.basis_option"])] = BASIS_OPTIONS[option]
    results = formula_results(track, year, cells)
    cells[COVER] = school
    if gone := [e.student_no for e in lists.get(Indicator.DROPOUT, ()) if e.student_no not in data.students]:
        warnings.append(f"중도탈락 소명자 중 학생 명단(양식 1)에 없는 {len(gone)}명은 성명·국적·학과를 직접 적으세요: {', '.join(gone)}")
    if no_term := [e.student_no for e in lists.get(Indicator.DROPOUT, ()) if not e.row.term]:
        warnings.append(f"중도탈락 소명자 중 연도/학기가 없는 {len(no_term)}명은 엑셀에 직접 적으세요: {', '.join(no_term)}")
    form = FilledForm(cells, results, rosters(track, year, lists, outcomes, data, ctx), warnings)
    for code, (table, rule) in (typed or {}).items():
        made = tables.fill(code, table, rule, load_table_cells(year)[code])
        for name in ("cells", "results", "formulas", "amounts"):
            getattr(form, name).update(getattr(made, name))
        form.inserted += made.inserted
    return form
