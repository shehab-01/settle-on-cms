"""Scenarios checked against LibreOffice-recalculated 02 templates.

Formula-level scenarios exercise the Decimal implementations directly (ties at x.xx5, negatives, zero
denominators, large schools, seeded random values). Engine-level scenarios run the calculation modules on
roster data and check the aggregated cells they produce.
"""

from __future__ import annotations

import random
from collections.abc import Callable

from ieqas.calc import formulas as F
from tests.parity import Scenario

TRACKS = ("new", "monitoring", "survey")
RANDOM_PER_SLOT = 8


def _tuition(track: str, sid: str, stage: str, b: int, c: int, d: int, e: int, f: int, g: int) -> Scenario:
    return Scenario(sid, track, "tuition", stage, dict(b=b, c=c, d=d, e=e, f=f, g=g), F.tuition_ratio(b, c, d, e, f, g))


def _law(track: str, sid: str, stage: str, enrolled: int, programs: list[int]) -> Scenario:
    return Scenario(sid, track, "law_edu", stage, {"enrolled": enrolled, "programs": programs},
                    F.law_rate(enrolled, sum(programs)))


def _lang(track: str, sid: str, indicator: str, stage: str, nums: list[int], dens: list[int]) -> Scenario:
    inputs = {f"n{i + 1}": v for i, v in enumerate(nums)} | {"d1": dens[0], "d2": dens[1]}
    return Scenario(sid, track, indicator, stage, inputs, F.lang_ratio(nums, dens))


def formula_scenarios() -> list[Scenario]:
    out: list[Scenario] = []
    for t_index, track in enumerate(TRACKS):
        rnd = random.Random(20261221 + t_index)
        for stage in ("before", "after"):
            p = f"{track}.{stage}"
            # 등록금: exact tie 84.665 → 84.67; negative tie −84.665 → −84.67 (away from zero); #DIV/0!; large school
            out.append(_tuition(track, f"{p}.tuition.tie", stage, 2, 20000, 3067, 4, 40000, 0))
            out.append(_tuition(track, f"{p}.tuition.neg_tie", stage, 2, 3067, 20000, 4, 40000, 0))
            out.append(_tuition(track, f"{p}.tuition.div0", stage, 0, 0, 0, 10, 50000, 1000))
            out.append(_tuition(track, f"{p}.tuition.large", stage, 18734, 81_234_567, 9_876_543, 41_222,
                                203_456_789, 37_654_321))
            for i in range(RANDOM_PER_SLOT):
                b, e = rnd.randint(1, 3000), rnd.randint(50, 30000)
                c = b * rnd.randint(2000, 9000) + rnd.randint(0, 999)
                f = e * rnd.randint(3000, 9000) + rnd.randint(0, 999)
                out.append(_tuition(track, f"{p}.tuition.r{i}", stage, b, c, rnd.randint(0, c * 6 // 10), e, f,
                                    rnd.randint(0, f * 4 // 10)))
            # 법령교육: 337/800 = 42.125 → 42.13; 1/800 = 0.125 → 0.13; #DIV/0!
            out.append(_law(track, f"{p}.law.tie", stage, 800, [300, 37]))
            out.append(_law(track, f"{p}.law.tie_small", stage, 800, [1]))
            out.append(_law(track, f"{p}.law.div0", stage, 0, [0]))
            for i in range(RANDOM_PER_SLOT):
                enrolled = rnd.randint(1, 5000)
                left, programs = enrolled, []
                for _ in range(rnd.randint(1, 5)):
                    take = rnd.randint(0, left)
                    programs.append(take)
                    left -= take
                out.append(_law(track, f"{p}.law.r{i}", stage, enrolled, programs))
            # 언어: numerators summing to 337 of 800 (tie), zero denominators, random
            for ind in ("lang_new", "lang_enrolled"):
                k = 4 if (ind == "lang_new" and stage == "before") else 6 if stage == "before" else 8
                tie = [337 - 10 * (k - 1)] + [10] * (k - 1)
                out.append(_lang(track, f"{p}.{ind}.tie", ind, stage, tie, [700, 100]))
                out.append(_lang(track, f"{p}.{ind}.div0", ind, stage, [0] * k, [0, 0]))
                for i in range(RANDOM_PER_SLOT):
                    d1, d2 = rnd.randint(0, 3000), rnd.randint(0, 800)
                    d1 = d1 or 1
                    budget, nums = d1 + d2, []
                    for _ in range(k):
                        take = rnd.randint(0, budget // 3)
                        nums.append(take)
                        budget -= take
                    out.append(_lang(track, f"{p}.{ind}.r{i}", ind, stage, nums, [d1, d2]))
    return out


# Calculation modules register builders here (each returns engine-level scenarios).
ENGINE_BUILDERS: list[Callable[[], list[Scenario]]] = []


def all_scenarios() -> list[Scenario]:
    scenarios = formula_scenarios()
    for build in ENGINE_BUILDERS:
        scenarios.extend(build())
    ids = [s.id for s in scenarios]
    assert len(ids) == len(set(ids)), "duplicate scenario ids"
    return scenarios


# ─────────────── engine-level: 등록금 ───────────────


def tuition_engine_scenarios() -> list[Scenario]:
    from datetime import date

    from ieqas.calc.tuition import DomesticIn, TuitionRecordIn, compute_tuition
    from tests.builders import ctx, student

    out: list[Scenario] = []
    types = ["성적우수", "저소득층", "근로", "교직원", "기타", "외국인전형", "교외", "생활비성", None]
    for t_index, track in enumerate(TRACKS):
        rnd = random.Random(500 + t_index)
        students, records, row = {}, [], 0
        for i in range(240):
            no = f"2025{i:04d}"
            students[no] = student(no)
            for semester, paid in (("2025-2", date(2025, 9, 1)), ("2026-1", date(2026, 3, 2))):
                if rnd.random() < 0.15:
                    continue
                row += 1
                amount = rnd.randint(0, 3_000_000) if rnd.random() < 0.6 else 0
                records.append(TuitionRecordIn(
                    row_no=row, student_no=no, semester=semester,
                    billed_amount=rnd.randint(3_000_000, 5_600_000) + rnd.randint(0, 999),
                    paid_date=paid if rnd.random() > 0.05 else date(2026, 7, 1),
                    payment_method=rnd.choice(["완납"] * 8 + ["분할", "일부"]),
                    refunded_or_leave=rnd.random() < 0.03, refunded=False,
                    scholarship_amount=amount, scholarship_type=rnd.choice(types) if amount else None,
                    scholarship_confirmed=True if amount else None, scholarship_settled=True if amount else None,
                    scholarship_paid_date=paid if amount else None, is_claim=rnd.random() < 0.04,
                ))
        domestic = [DomesticIn("2025-2", 6_123, 6_123 * 4_321_987 + 777, 3_456_789_123),
                    DomesticIn("2026-1", 5_987, 5_987 * 4_401_234 + 555, 3_210_987_654)]
        result = compute_tuition(records, students, domestic, ctx(track, "univ4", is_capital=True))
        for value in (result.before, result.after):
            out.append(Scenario(f"engine.{track}.{value.stage}.tuition", track, "tuition", value.stage,
                                dict(value.cells), value.ratio))
    return out


ENGINE_BUILDERS.append(tuition_engine_scenarios)


# ─────────────── engine-level: 법령교육 ───────────────


def law_engine_scenarios() -> list[Scenario]:
    from datetime import date

    from ieqas.calc.law_edu import LawAttendanceIn, LawProgramIn, compute_law_edu
    from tests.builders import ctx, student

    out: list[Scenario] = []
    for t_index, track in enumerate(TRACKS):
        rnd = random.Random(900 + t_index)
        students = {}
        for i in range(613):
            status = rnd.choice(["재학"] * 8 + ["휴학", "졸업"])
            students[f"S{i:04d}"] = student(f"S{i:04d}", enrollment_status=status,
                                           status_changed_on=date(2025, 10, 1) if status != "재학" else None,
                                           program_level=rnd.choice(["학부"] * 4 + ["석사", "박사"]))
        programs = [LawProgramIn(f"P{k}", f"프로그램 {k}", date(2025, 4 + k, 10), rnd.choice([60, 90, 120, 45]),
                                 rnd.random() > 0.1) for k in range(1, 6)]
        attendance, row = [], 0
        for no in students:
            for p in rnd.sample(programs, rnd.randint(0, 2)):
                row += 1
                attendance.append(LawAttendanceIn(row, no, p.program_id, rnd.random() > 0.1, rnd.random() < 0.05))
        result = compute_law_edu(students, programs, attendance, ctx(track, "univ4"))
        for value in (result.before, result.after):
            inputs = {"enrolled": value.cells["enrolled"], "programs": [p["count"] for p in value.detail["programs"]]}
            out.append(Scenario(f"engine.{track}.{value.stage}.law", track, "law_edu", value.stage, inputs,
                                value.ratio))
    return out


ENGINE_BUILDERS.append(law_engine_scenarios)


# ─────────────── engine-level: 공인 언어능력 (신입·재학) ───────────────


def lang_engine_scenarios() -> list[Scenario]:
    from datetime import date
    from decimal import Decimal

    from ieqas.calc.language import LangClaimIn, LanguageScoreIn, compute_lang_enrolled, compute_lang_new
    from tests.builders import ctx, student

    english = [("TOEFL_PBT", 480, 600), ("TOEFL_CBT", 170, 230), ("IELTS", 4, 8), ("TEPS", 500, 700),
               ("NEW_TEPS", 250, 400)]
    out: list[Scenario] = []
    for t_index, track in enumerate(TRACKS):
        rnd = random.Random(1300 + t_index)
        students, scores, claims_new, claims_enr = {}, [], [], []
        for i in range(700):
            no = f"L{i:04d}"
            new = rnd.random() < 0.35
            term = rnd.choice(["2025-2", "2026-1"]) if new else rnd.choice(["2023-1", "2024-1", "2024-2", "2025-1"])
            year, half = term.split("-")
            entry = rnd.choice(["한국어 비예체능"] * 5 + ["한국어 예체능", "영어트랙", "영어트랙"])
            students[no] = student(
                no, program_level=rnd.choice(["학부"] * 4 + ["석사", "박사"]), admission_term=term,
                admission_date=date(int(year), 3 if half == "1" else 9, 1),
                admission_kind=rnd.choice(["신입", "신입", "편입", "재입학"]), entry_track=entry,
                enrollment_status=rnd.choice(["재학"] * 8 + ["휴학", "자퇴"]),
                status_changed_on=date(2026, 3, 15) if rnd.random() < 0.2 else None,
                english_country=entry == "영어트랙" and rnd.random() < 0.3,
            )
            for k in range(rnd.randint(0, 2)):
                on = date(2025, rnd.randint(1, 12), 1) if rnd.random() < 0.85 else date(2026, 4, rnd.randint(1, 2))
                if rnd.random() < 0.7:
                    scores.append(LanguageScoreIn(len(scores) + 1, no, "TOPIK", grade=f"{rnd.randint(1, 6)}급",
                                                  test_date=on))
                else:
                    family, lo, hi = rnd.choice(english)
                    scores.append(LanguageScoreIn(len(scores) + 1, no, family, Decimal(rnd.randint(lo, hi)),
                                                  test_date=on))
            if rnd.random() < 0.25:
                claims_new.append(LangClaimIn(no, rnd.choice([1, 2, 3, 5, 5, 5, 6, 9, 10]),
                                              rnd.choice(["claimed", "accepted", "rejected"])))
            if rnd.random() < 0.2:
                claims_enr.append(LangClaimIn(no, rnd.choice([1, 2, 2, 3, 5, 8, 9])))
        c = ctx(track, "univ4")
        for indicator, result in (("lang_new", compute_lang_new(students, scores, claims_new, c)),
                                  ("lang_enrolled", compute_lang_enrolled(students, scores, claims_enr, c))):
            for value in (result.before, result.after):
                out.append(Scenario(f"engine.{track}.{value.stage}.{indicator}", track, indicator, value.stage,
                                    dict(value.cells), value.ratio))
    return out


ENGINE_BUILDERS.append(lang_engine_scenarios)
