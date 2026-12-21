"""CMS codes ↔ IEQAS core vocabulary (decision #45).

The CMS stores categorical columns as English codes (``ENROLLED``, ``4YEAR``, ...) because the
existing pages, filters and seeds use them; the calculation core (``backend/ieqas``) works in
its own values (``재학``, ``univ4``, ...). This module is the one place that translates, so
neither side learns the other's spelling. Free text the rules compare as-is (납부방법,
장학금 유형, 인정유형) is stored as the form's Korean text and needs no mapping.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import TypeVar

from ieqas.domain import (
    AdmissionKind,
    EnrollmentStatus,
    EntryTrack,
    Indicator,
    ProgramLevel,
    SchoolType,
)

# tenants.school_type
SCHOOL_TYPE: dict[str, SchoolType] = {
    "4YEAR": SchoolType.UNIV4,
    "COLLEGE": SchoolType.COLLEGE,
    "GRAD_SCHOOL": SchoolType.GRAD_UNIV,
}

# students.academic_status (학적상태)
ACADEMIC_STATUS: dict[str, EnrollmentStatus] = {
    "ENROLLED": EnrollmentStatus.ENROLLED,
    "LEAVE": EnrollmentStatus.LEAVE,
    "WITHDRAWN": EnrollmentStatus.WITHDRAWN,
    "EXPELLED": EnrollmentStatus.EXPELLED,
    "GRADUATED": EnrollmentStatus.GRADUATED,
    "COMPLETED": EnrollmentStatus.COMPLETED,
}

# students.degree_program (과정구분)
DEGREE_PROGRAM: dict[str, ProgramLevel] = {
    "UNDERGRAD": ProgramLevel.UNDERGRAD,
    "ASSOCIATE": ProgramLevel.ASSOCIATE,
    "MASTERS": ProgramLevel.MASTER,
    "DOCTORAL": ProgramLevel.DOCTOR,
    "INTEGRATED": ProgramLevel.INTEGRATED,
    "PRO_TECH_MASTER": ProgramLevel.PRO_TECH_MASTER,
}

# students.admission_kind (입학구분)
ADMISSION_KIND: dict[str, AdmissionKind] = {
    "FRESHMAN": AdmissionKind.FRESHMAN,
    "TRANSFER": AdmissionKind.TRANSFER,
    "READMISSION": AdmissionKind.READMISSION,
}

# students.entry_track (입학트랙)
ENTRY_TRACK: dict[str, EntryTrack] = {
    "KO_GENERAL": EntryTrack.KO_GENERAL,
    "KO_ARTS": EntryTrack.KO_ARTS,
    "ENGLISH": EntryTrack.ENGLISH,
}

# core indicator → (indicators.code, indicator_results.applicant_type). 언어 신입/재학 share
# the LANGUAGE indicator row and differ by applicant_type, as the old monitoring pages do.
INDICATOR_CODE: dict[Indicator, tuple[str, str | None]] = {
    Indicator.ILLEGAL_STAY: ("ILLEGAL_STAY", None),
    Indicator.DROPOUT: ("DROPOUT_RATE", None),
    Indicator.TUITION: ("TUITION_BURDEN", None),
    Indicator.LAW_EDU: ("KOREAN_LAW_EDU", None),
    Indicator.LANG_NEW: ("LANGUAGE", "NEW"),
    Indicator.LANG_ENROLLED: ("LANGUAGE", "ENROLLED"),
    Indicator.VIDEO30: ("VIDEO30", None),
}

# Legacy tenants.region value meaning 수도권, used only while tenants.sido is empty.
LEGACY_CAPITAL_REGION = "METRO"

T = TypeVar("T")


class VocabError(ValueError):
    """A stored value the mapping does not know: a bad row or a mapping that fell behind."""


def to_core(mapping: Mapping[str, T], code: str | None) -> T | None:
    """CMS code → core value; None stays None (an optional column left empty)."""
    if code is None:
        return None
    try:
        return mapping[code]
    except KeyError:
        raise VocabError(f"알 수 없는 코드입니다: {code!r}") from None


def from_core(mapping: Mapping[str, T], value: T | str | None) -> str | None:
    """Core value (or its text, e.g. a parsed form cell) → CMS code; None stays None."""
    if value is None:
        return None
    for code, core in mapping.items():
        if core == value:
            return code
    raise VocabError(f"알 수 없는 값입니다: {value!r}")


def indicator_code(indicator: Indicator | str) -> tuple[str, str | None]:
    """Core indicator → (indicators.code, applicant_type) for indicator_results rows."""
    try:
        return INDICATOR_CODE[Indicator(indicator)]
    except (KeyError, ValueError):
        raise VocabError(f"알 수 없는 지표입니다: {indicator!r}") from None


def core_indicator(code: str, applicant_type: str | None = None) -> Indicator:
    """(indicators.code, applicant_type) → core indicator. Inverse of indicator_code."""
    for indicator, key in INDICATOR_CODE.items():
        if key == (code, applicant_type):
            return indicator
    raise VocabError(f"알 수 없는 지표입니다: {code!r} / {applicant_type!r}")


def is_capital(sido: str | None, legacy_region: str | None, capital_sidos: Iterable[str]) -> bool:
    """수도권 여부 (decision #50). ``capital_sidos`` comes from rule REGION_CAPITAL; a school
    whose 시·도 is not set yet falls back to the legacy METRO/NON_METRO column.
    """
    if sido:
        return sido in set(capital_sidos)
    return legacy_region == LEGACY_CAPITAL_REGION
