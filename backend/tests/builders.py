"""Small builders for calculation tests."""

from __future__ import annotations

from datetime import date

from ieqas.calc.types import CalcContext, StudentIn
from ieqas.rules.loader import seed_ruleset


def ctx(track: str = "monitoring", school_type: str = "univ4", **kwargs) -> CalcContext:
    return CalcContext(track=track, school_type=school_type, rules=seed_ruleset(track=track, school_type=school_type),
                       **kwargs)


def student(no: str, **kwargs) -> StudentIn:
    defaults = dict(
        name=f"학생{no}",
        program_level="학부",
        admission_kind="신입",
        admission_term="2024-1",
        admission_date=date(2024, 3, 1),
        entry_track="한국어 비예체능",
        enrollment_status="재학",
    )
    defaults.update(kwargs)
    return StudentIn(student_no=no, **defaults)


def roster(*students: StudentIn) -> dict[str, StudentIn]:
    return {s.student_no: s for s in students}
