"""한국법령 이해교육 이수율 (WO-05): 신규 B-1 / 모니터링 핵심3 / 실태조사 핵심2.

① students of the school type's population who were 재학 on the option's basis date (optionally excluding
   those who left — 자퇴·제적·휴학 — after the basis date within the window);
② students of ① who completed a qualifying program: in the window, at least the minimum minutes, required
   topic (성희롱·성매매·가정폭력 법령) included. A student counts once, under their earliest program, so the
   per-program counts add up like the form's E12:E16 → E17.

소명 (소명 후 only): a 소명자's form (7) row counts like any other. Three 사유 (WO-V3) count without a qualifying
program, and without a form (7) row: 입학 전 이수, 사회통합프로그램 5단계 이상, 조기적응프로그램. Without 증빙 they count and
are marked "증빙 필요" like every other 소명 (WO-R1). They are counted on their own line (``DIRECT``), so program counts + that line = ②. The rule LAW_DIRECT_PLACEMENT can
put them on the first qualifying program's row instead (WO-R3, until 재단 answers F-6); ② does not change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ieqas.calc.common import (
    NOTE_NO_EVIDENCE_SKIPPED,
    apply_rule,
    came_back_after,
    came_back_note,
    claims_summary,
    enrolled_on,
    evidence_rule,
    levels,
    missing_value,
)
from ieqas.calc.formulas import law_rate
from ieqas.calc.types import CalcContext, IndicatorValue, StudentIn
from ieqas.core.terms import term_of
from ieqas.domain import (
    LAW_DIRECT_REASONS,
    LAW_OTHER_PROGRAMS,
    EnrollmentStatus,
    Indicator,
    Judgment,
    ResultStatus,
    Stage,
    claim_label,
)

DIRECT = ""  # the "program" of a 소명 counted by its 사유
DIRECT_NAME = "소명 인정 (교육프로그램 외)"
PLACE_ON_PROGRAM = "program"  # LAW_DIRECT_PLACEMENT: "line" (default) or this

LEAVER_STATUSES = frozenset({EnrollmentStatus.WITHDRAWN, EnrollmentStatus.EXPELLED, EnrollmentStatus.LEAVE})

# Why a 소명자 did not add to 소명 후 (the 소명 screen shows these per student).
CLAIM_ALREADY = ("already_met", "소명 전에 이미 산입됨 (다른 이수 기록)")
CLAIM_NO_EVIDENCE = ("no_evidence", NOTE_NO_EVIDENCE_SKIPPED)
CLAIM_OUTSIDE = ("outside", "기준일 재학생이 아니어서 산입하지 않음")
CLAIM_NOT_COMPLETED = ("not_counted", "이수 여부가 N이라 산입하지 않음")
CLAIM_UNKNOWN_PROGRAM = ("not_counted", "운영현황(양식 9)에 없는 프로그램")
CLAIM_NO_ROW = ("not_counted", "이수 행(양식 7)이 없어 반영하지 않음: 입학 전 이수·사회통합프로그램·조기적응프로그램만 가능")
CLAIM_TOPIC = ("not_counted", "필수주제(성희롱·성매매·가정폭력 법령)가 없는 교육")
CLAIM_PROGRAM_FAILS = ("not_counted", "인정 요건을 갖추지 못한 교육")


@dataclass(frozen=True)
class LawProgramIn:
    program_id: str
    name: str
    edu_date: date
    minutes: int
    topic_required_included: bool
    topic: str = ""  # 주요내용 (B-1 세부현황)


@dataclass(frozen=True)
class LawAttendanceIn:
    row_no: int
    student_no: str
    program_id: str
    completed: bool
    is_claim: bool = False
    claim_evidence: bool = False  # an evidence file attached to this student's 법령교육 소명
    claim_reason: int | None = None  # 소명 사유 (ROW_CLAIM_REASONS); None = 미입력
    claim_memo: str | None = None
    has_row: bool = True  # False: a 소명 entered on screen for a student without a form (7) row


@dataclass
class LawProgramRow:
    program_id: str
    name: str
    edu_date: date
    minutes: int
    topic_required_included: bool
    qualifies: bool
    reasons: list[str]
    count_before: int = 0
    count_after: int = 0
    topic: str = ""


@dataclass
class LawAttendanceRow:
    """One form (7) row as the B-1 세부현황 명단 shows it: counted at each stage, or why not."""

    row_no: int
    student_no: str
    program_id: str
    completed: bool
    is_claim: bool
    counted_before: bool
    counted_after: bool
    reasons: list[str] = field(default_factory=list)
    claim_reason: int | None = None
    claim_label: str | None = None
    claim_memo: str | None = None
    direct: bool = False  # counted by its 사유, not by the program
    has_row: bool = True
    needs_evidence: bool = False  # 증빙 필요 (WO-R1)


@dataclass
class LawOutcome:
    before: IndicatorValue
    after: IndicatorValue
    programs: list[LawProgramRow]
    population: list[str]
    excluded_leavers: list[str] = field(default_factory=list)
    attendance: list[LawAttendanceRow] = field(default_factory=list)


def population(students: dict[str, StudentIn], ctx: CalcContext) -> tuple[list[str], list[str], date, date, date]:
    rules = ctx.rules
    opt = ctx.law_basis_option
    basis = rules.date("LAW_PERIOD", variant=opt, param="basis_date")
    start = rules.date("LAW_PERIOD", variant=opt, param="window_start")
    end = rules.date("LAW_PERIOD", variant=opt, param="window_end")
    allowed = levels(rules, "LAW_POPULATION")
    members, leavers = [], []
    for s in sorted(students.values(), key=lambda s: s.student_no):
        if s.program_level not in allowed or not enrolled_on(s, basis):
            continue
        left_in_window = (
            s.enrollment_status in LEAVER_STATUSES
            and s.status_changed_on is not None
            and basis < s.status_changed_on <= end
        )
        if ctx.law_exclude_leavers and left_in_window:
            leavers.append(s.student_no)
            continue
        members.append(s.student_no)
    return members, leavers, basis, start, end


def compute_law_edu(
    students: dict[str, StudentIn],
    programs: list[LawProgramIn],
    attendance: list[LawAttendanceIn],
    ctx: CalcContext,
) -> LawOutcome:
    rules = ctx.rules
    if not students or (not programs and not attendance):
        msg = "학생 기본정보(양식 1) 업로드 필요" if not students else "법령교육 운영현황(양식 9)·이수 명단(양식 7) 업로드 필요"
        threshold = rules.get("LAW_EDU").threshold_text
        return LawOutcome(missing_value(Indicator.LAW_EDU, Stage.BEFORE, msg, threshold),
                          missing_value(Indicator.LAW_EDU, Stage.AFTER, msg, threshold), [], [])
    members, leavers, basis, start, end = population(students, ctx)
    member_set = set(members)
    allowed = levels(rules, "LAW_POPULATION")
    came_back = [s.student_no for s in students.values() if s.program_level in allowed and came_back_after(s, basis)]
    min_minutes = rules.get("LAW_EDU_MIN_MINUTES")
    min_sessions = rules.find("LAW_EDU_MIN_SESSIONS")
    rate_rule = rules.get("LAW_EDU")

    rows: dict[str, LawProgramRow] = {}
    for p in sorted(programs, key=lambda p: (p.edu_date, p.program_id)):
        reasons = []
        if not min_minutes.holds(p.minutes):
            reasons.append(f"교육시간 {min_minutes.threshold_text} 아님")
        if not p.topic_required_included:
            reasons.append("필수주제(성희롱·성매매·가정폭력 법령) 미포함")
        if not (start <= p.edu_date <= end):
            reasons.append("평가 기간 밖")
        rows[p.program_id] = LawProgramRow(p.program_id, p.name, p.edu_date, p.minutes, p.topic_required_included,
                                           qualifies=not reasons, reasons=reasons, topic=p.topic)
    qualifying_sessions = sum(1 for r in rows.values() if r.qualifies)

    evidence = evidence_rule(rules, Indicator.LAW_EDU)
    assigned_by_stage: dict[str, dict[str, str]] = {}
    blocked: set[str] = set()
    direct = {id(a): _direct_problem(a, rows) for a in attendance
              if a.is_claim and a.claim_reason in LAW_DIRECT_REASONS}
    counted_by_reason: dict[str, int] = {}  # 학번 → id of the 소명 that counts the student

    def stage_value(stage: str) -> IndicatorValue:
        assigned: dict[str, str] = {}
        assigned_by_stage[stage] = assigned
        outside: set[str] = set()
        unknown_programs: set[str] = set()
        ordered = sorted(
            attendance,
            key=lambda a: (rows[a.program_id].edu_date if a.program_id in rows else date.max, a.program_id, a.row_no),
        )
        for a in ordered:
            if stage == Stage.BEFORE and a.is_claim:
                continue
            if id(a) in direct or not a.completed or not a.has_row:
                continue
            program = rows.get(a.program_id)
            if program is None:
                unknown_programs.add(a.program_id)
                continue
            if not program.qualifies:
                continue
            if a.student_no not in member_set:
                outside.add(a.student_no)
                continue
            if a.is_claim and evidence.blocks(a.claim_reason, a.claim_evidence):
                blocked.add(a.student_no)
                continue
            assigned.setdefault(a.student_no, a.program_id)
        for a in ordered if stage == Stage.AFTER else ():
            if id(a) not in direct or direct[id(a)] is not None or a.student_no in assigned:
                continue
            if a.student_no not in member_set:
                outside.add(a.student_no)
            elif evidence.blocks(a.claim_reason, a.claim_evidence):
                blocked.add(a.student_no)
            else:
                assigned[a.student_no] = DIRECT
                counted_by_reason[a.student_no] = id(a)
        counts: dict[str, int] = {}
        for pid in assigned.values():
            counts[pid] = counts.get(pid, 0) + 1
        placed_on = _direct_program(rules, rows) if counts.get(DIRECT) else None
        direct_count = counts.get(DIRECT, 0)
        if placed_on is not None:
            counts[placed_on] = counts.get(placed_on, 0) + counts.pop(DIRECT)
        for pid, row in rows.items():
            if stage == Stage.BEFORE:
                row.count_before = counts.get(pid, 0)
            else:
                row.count_after = counts.get(pid, 0)

        enrolled, participants = len(members), len(assigned)
        value = IndicatorValue(
            indicator=Indicator.LAW_EDU, stage=stage, status=ResultStatus.OK,
            ratio=law_rate(enrolled, participants), numerator=participants, denominator=enrolled,
            threshold=rate_rule.threshold_text, cells={"enrolled": enrolled, "participants": participants},
            detail={
                "basis_date": basis.isoformat(), "window": [start.isoformat(), end.isoformat()],
                "programs": [{"program_id": pid, "name": rows[pid].name, "count": n}
                             for pid, n in counts.items() if pid != DIRECT],
            },
        )
        value.detail["programs"].sort(key=lambda p: (rows[p["program_id"]].edu_date, p["program_id"]))
        if counts.get(DIRECT):
            value.detail["programs"].append({"program_id": DIRECT, "name": DIRECT_NAME, "count": counts[DIRECT]})
        value.detail["direct_claims"] = direct_count
        value.detail["direct_program"] = placed_on  # the program row that holds them, or None: a line of their own
        if value.ratio is None:
            value.status = ResultStatus.NOT_COMPUTABLE
            value.warnings.append("산출 불가: 기준일 재학생이 없습니다")
        apply_rule(value, rate_rule)
        if min_sessions is not None and not min_sessions.holds(qualifying_sessions):
            value.warnings.append("인정 요건(연 1회 이상, 1시간 이상, 필수주제 포함)을 갖춘 교육이 없습니다")
            if value.judgment == Judgment.MET:
                value.judgment = Judgment.NOT_MET
        if outside:
            value.warnings.append(f"기준일 재학생이 아닌 이수자 {len(outside)}명은 산입하지 않았습니다")
        if came_back:
            value.warnings.append(came_back_note(came_back, f"기준일({basis.isoformat()})", "모수에서 뺐습니다"))
        if unknown_programs:
            value.warnings.append(f"운영현황(양식 9)에 없는 프로그램ID: {', '.join(sorted(unknown_programs))}")
        return value

    before = stage_value(Stage.BEFORE)
    after = stage_value(Stage.AFTER)
    blocked -= set(assigned_by_stage[Stage.AFTER])  # counted by another of the student's rows
    claimed = {a.student_no: a for a in attendance if a.is_claim}
    added = set(assigned_by_stage[Stage.AFTER]) - set(assigned_by_stage[Stage.BEFORE])
    counted = added & set(claimed)
    rows_out = _attendance_rows(attendance, rows, member_set, assigned_by_stage, blocked, direct, counted_by_reason)
    for row, a in zip(rows_out, roster_order(attendance, rows), strict=True):
        row.needs_evidence = (a.is_claim and a.student_no in counted | blocked
                              and (row.counted_after or a.student_no in blocked)
                              and evidence.missing(a.claim_reason, a.claim_evidence))
    after.detail["claims"] = claims_summary(len(claimed), len(counted),
                                            len({r.student_no for r in rows_out if r.needs_evidence}))
    after.detail["claims_counted"] = sorted(counted)
    after.detail["claim_status"] = {no: _claim_status(no, counted, assigned_by_stage[Stage.BEFORE], blocked,
                                                      member_set, attendance, rows, direct)
                                    for no in sorted(claimed)}
    if blocked - added:
        after.warnings.append(f"소명자 {len(blocked - added)}명: {NOTE_NO_EVIDENCE_SKIPPED}")
    return LawOutcome(before=before, after=after, programs=list(rows.values()), population=members,
                      excluded_leavers=leavers, attendance=rows_out)


def _direct_program(rules, programs: dict[str, LawProgramRow]) -> str | None:
    """The program row that takes the students counted by their 사유 (WO-R3), or None for a line of their own."""
    if not rules.has("LAW_DIRECT_PLACEMENT") or rules.text("LAW_DIRECT_PLACEMENT") != PLACE_ON_PROGRAM:
        return None
    return next((pid for pid, p in programs.items() if p.qualifies), None)  # rows are in 교육일자 order


def _direct_problem(a: LawAttendanceIn, programs: dict[str, LawProgramRow]) -> tuple[str, str] | None:
    """Why a 소명 with one of the three 사유 cannot count (besides 증빙 and the population), or None."""
    if a.claim_reason in LAW_OTHER_PROGRAMS or not a.has_row:
        return None
    if not a.completed:  # 입학 전 이수 of a form (7) row
        return CLAIM_NOT_COMPLETED
    program = programs.get(a.program_id)
    return CLAIM_TOPIC if program is not None and not program.topic_required_included else None


def roster_order(attendance: list[LawAttendanceIn], programs: dict[str, LawProgramRow]) -> list[LawAttendanceIn]:
    """The form's 명단 order (WO-V4): the 학기 of the education, 소명자 first in each, then the upload row. A 소명
    without a program has no 학기 and comes last."""
    def key(a):
        program = programs.get(a.program_id)
        return term_of(program.edu_date) if program else "9999", not a.is_claim, not a.has_row, a.row_no, a.student_no

    return sorted(attendance, key=key)


def _attendance_rows(attendance, programs, members, assigned_by_stage, blocked, direct,
                     counted_by_reason) -> list[LawAttendanceRow]:
    """Each attendance row with whether it is the one counted for its student, and why it is not."""
    out = []
    for a in roster_order(attendance, programs):
        by_reason = id(a) in direct
        counted = {stage: a.has_row and not by_reason and assigned_by_stage[stage].get(a.student_no) == a.program_id
                   for stage in assigned_by_stage}
        reasons = []
        program = programs.get(a.program_id)
        if by_reason:
            counted[Stage.AFTER] = counted_by_reason.get(a.student_no) == id(a)
            if direct[id(a)] is not None:
                reasons.append(direct[id(a)][1])
            elif a.student_no not in members:
                reasons.append("기준일 재학생 아님")
            elif a.student_no in blocked:
                reasons.append(NOTE_NO_EVIDENCE_SKIPPED)
            elif not counted[Stage.AFTER]:
                reasons.append("중복 참여: 다른 이수 기록으로 1명으로 계산")
        elif not a.has_row:
            reasons.append(CLAIM_NO_ROW[1])
        elif not a.completed:
            reasons.append("미이수")
        elif program is None:
            reasons.append("운영현황(양식 9)에 없는 프로그램")
        elif not program.qualifies:
            reasons.extend(program.reasons)
        elif a.student_no not in members:
            reasons.append("기준일 재학생 아님")
        elif a.is_claim and a.student_no in blocked:
            reasons.append(NOTE_NO_EVIDENCE_SKIPPED)
        elif not counted[Stage.AFTER] and a.student_no in assigned_by_stage[Stage.AFTER]:
            reasons.append("중복 참여: 다른 프로그램에서 1명으로 계산")
        out.append(LawAttendanceRow(a.row_no, a.student_no, a.program_id, a.completed, a.is_claim,
                                    counted_before=counted[Stage.BEFORE], counted_after=counted[Stage.AFTER],
                                    reasons=reasons, claim_reason=a.claim_reason if a.is_claim else None,
                                    claim_label=claim_label(Indicator.LAW_EDU, a.claim_reason) if a.is_claim else None,
                                    claim_memo=a.claim_memo if a.is_claim else None,
                                    direct=by_reason, has_row=a.has_row))
    return out


def _claim_status(no, counted, before, blocked, members, attendance, programs, direct) -> dict:
    """The status and note the 소명 screen shows for one 법령교육 소명자."""
    if no in counted:
        return {"status": "counted", "note": None}
    if no in before:
        status, note = CLAIM_ALREADY
    elif no in blocked:
        status, note = CLAIM_NO_EVIDENCE
    elif no not in members:
        status, note = CLAIM_OUTSIDE
    else:
        claims = [a for a in attendance if a.is_claim and a.student_no == no]
        problems = [direct[id(a)] for a in claims if direct.get(id(a))]
        rows = [a for a in claims if id(a) not in direct and a.has_row]
        if problems:
            status, note = problems[0]
        elif not rows:
            status, note = CLAIM_NO_ROW
        elif not any(a.completed for a in rows):
            status, note = CLAIM_NOT_COMPLETED
        elif all(a.program_id not in programs for a in rows if a.completed):
            status, note = CLAIM_UNKNOWN_PROGRAM
        else:
            failing = [programs[a.program_id] for a in rows if a.completed and a.program_id in programs]
            status, note = CLAIM_PROGRAM_FAILS
            reasons = sorted({r for p in failing for r in p.reasons})
            if reasons:
                note = f"{note}: {', '.join(reasons)}"
    return {"status": status, "note": note}
