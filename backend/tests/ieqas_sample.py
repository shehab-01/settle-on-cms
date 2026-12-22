"""One small 모니터링 school as the core's inputs (NRF's recalc-service fixture).

The pure pipeline test calculates it directly; the DB test writes the same school as CMS rows
and checks that ``ieqas_recalc.load_data`` gives back exactly this.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from ieqas.calc.dropout import DropoutDisclosureIn
from ieqas.calc.language import LangClaimIn, LanguageScoreIn
from ieqas.calc.law_edu import LawAttendanceIn, LawProgramIn
from ieqas.calc.tuition import DomesticIn, TuitionRecordIn
from ieqas.pipeline import TenantData
from tests.builders import ctx, student

N = 10
NEW = 4  # S00..S03 were admitted 2026-03 (신입 for 2026); the rest in 2024-03
SETTINGS = dict(illegal_stay_count_official=0, enrolled_foreign_count=10, total_foreign_count=10, is_capital=True)


def student_no(i: int) -> str:
    return f"S{i:02d}"


def sample_data() -> TenantData:
    data = TenantData()
    for i in range(N):
        new = i < NEW
        data.students[student_no(i)] = student(
            student_no(i), name=f"학생{i}", admission_term="2026-1" if new else "2024-1",
            admission_date=date(2026, 3, 1) if new else date(2024, 3, 1),
        )
    data.tuition = [
        TuitionRecordIn(i + 1, student_no(i), "2025-2", 4_000_000, date(2025, 8, 20), "완납", False, 500_000, "교내",
                        date(2025, 9, 15), None, False, False, refunded=False, scholarship_confirmed=True,
                        scholarship_settled=True)
        for i in range(N)
    ]
    # Both form (10) semesters; equal per-student values, so the ratio is that of one semester.
    data.domestic = [DomesticIn("2025-2", 1000, 4_000_000_000, 400_000_000),
                     DomesticIn("2026-1", 1000, 4_000_000_000, 400_000_000)]
    data.law_programs = [LawProgramIn("P1", "법령교육", date(2025, 5, 1), 60, True)]
    # S04..S08; S00..S03 were admitted 2026-03 and are not 재학 on 2025-04-01
    data.law_attendance = [LawAttendanceIn(i + 1, student_no(i + 4), "P1", True) for i in range(5)]
    data.scores = [LanguageScoreIn(i + 1, student_no(i), "TOPIK", None, "4급", date(2025, 12, 1)) for i in range(N)]
    data.claims_new = [LangClaimIn(student_no(0), 1)]
    data.dropout = DropoutDisclosureIn(10, 0, None, None)
    return data


def sample_ctx(track: str = "monitoring", school_type: str = "univ4"):
    return ctx(track, school_type, **SETTINGS)


# What NRF's test expected for this school (monitoring, univ4, 서울).
EXPECTED_TUITION_CELLS = {"b": 10, "c": 40000, "d": 5000, "e": 2000, "f": 8000000, "g": 800000}  # ④~⑥: two semesters
EXPECTED = {
    ("tuition", "before"): Decimal("97.22"),  # ② 40,000 ③ 5,000 over 10 vs ⑤ 4,000,000 ⑥ 400,000 over 1,000 (천원)
    ("law_edu", "before"): Decimal("83.33"),  # 5 / 6
    ("lang_new", "after"): Decimal("100.00"),
}
EXPECTED_COUNTS = {"good": 4, "missing": 0, "required": 3, "of": 4}
