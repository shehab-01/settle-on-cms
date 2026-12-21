"""The CMS ↔ core vocabulary (decision #45) covers both sides and matches the DB CHECKs."""

import os
import re

import pytest

# models → database builds an engine at import; it never connects in these tests.
os.environ.setdefault("DATABASE_URL", "postgresql://pytest:pytest@localhost/pytest")

from api.services import ieqas_vocab as v  # noqa: E402
from ieqas.domain import (  # noqa: E402
    AdmissionKind,
    EnrollmentStatus,
    EntryTrack,
    Indicator,
    ProgramLevel,
    SchoolType,
)
from models import Student, Tenant  # noqa: E402

MAPS = [
    (v.SCHOOL_TYPE, SchoolType, Tenant, "ck_tenants_school_type"),
    (v.ACADEMIC_STATUS, EnrollmentStatus, Student, "ck_students_status"),
    (v.DEGREE_PROGRAM, ProgramLevel, Student, "ck_students_degree"),
    (v.ADMISSION_KIND, AdmissionKind, Student, "ck_students_admission_kind"),
    (v.ENTRY_TRACK, EntryTrack, Student, "ck_students_entry_track"),
]
IDS = [m[3] for m in MAPS]


def _check_values(model, name: str) -> set[str]:
    for c in model.__table__.constraints:
        if c.name == name:
            return set(re.findall(r"'([^']+)'", str(c.sqltext)))
    raise AssertionError(f"{model.__name__} has no constraint {name}")


@pytest.mark.parametrize("mapping, enum, model, check", MAPS, ids=IDS)
def test_every_core_value_has_one_code(mapping, enum, model, check):
    assert sorted(mapping.values()) == sorted(enum), "each core value maps from exactly one CMS code"


@pytest.mark.parametrize("mapping, enum, model, check", MAPS, ids=IDS)
def test_codes_match_db_check(mapping, enum, model, check):
    assert set(mapping) == _check_values(model, check)


@pytest.mark.parametrize("mapping, enum, model, check", MAPS, ids=IDS)
def test_round_trip(mapping, enum, model, check):
    for code in mapping:
        assert v.from_core(mapping, v.to_core(mapping, code)) == code
    for value in enum:
        assert v.to_core(mapping, v.from_core(mapping, value)) == value
        assert v.from_core(mapping, str(value)) is not None  # a parsed cell's plain text works too


def test_none_passes_through_and_unknown_raises():
    assert v.to_core(v.ENTRY_TRACK, None) is None
    assert v.from_core(v.ENTRY_TRACK, None) is None
    with pytest.raises(v.VocabError):
        v.to_core(v.ACADEMIC_STATUS, "DROPPED")
    with pytest.raises(v.VocabError):
        v.from_core(v.ACADEMIC_STATUS, "퇴학")


def test_indicator_codes_cover_core_and_invert():
    assert set(v.INDICATOR_CODE) == set(Indicator)
    assert len(set(v.INDICATOR_CODE.values())) == len(Indicator)
    for indicator in Indicator:
        assert v.core_indicator(*v.indicator_code(indicator)) is indicator
    assert v.indicator_code("lang_new") == ("LANGUAGE", "NEW")
    with pytest.raises(v.VocabError):
        v.indicator_code("visa")
    with pytest.raises(v.VocabError):
        v.core_indicator("LANGUAGE")  # 언어 needs its applicant_type


def test_capital_uses_sido_then_legacy_region():
    capital = ("서울특별시", "인천광역시", "경기도")
    assert v.is_capital("경기도", "NON_METRO", capital) is True  # sido wins over the legacy column
    assert v.is_capital("부산광역시", "METRO", capital) is False
    assert v.is_capital(None, "METRO", capital) is True
    assert v.is_capital("", "NON_METRO", capital) is False
