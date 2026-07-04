"""Excel upload template registry.

Each template declares its columns, header aliases (English canonical + Korean),
per-cell validators, target table, and 학번-matching policy. Adding a template =
adding a spec here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Callable, Optional

# --- value normalizers -------------------------------------------------------

STATUS_MAP = {
    "재학": "ENROLLED", "휴학": "LEAVE", "졸업": "GRADUATED", "제적": "EXPELLED",
    "enrolled": "ENROLLED", "leave": "LEAVE", "graduated": "GRADUATED", "expelled": "EXPELLED",
}
DEGREE_MAP = {
    "학부": "UNDERGRAD", "학사": "UNDERGRAD", "석사": "MASTERS", "박사": "DOCTORAL",
    "undergrad": "UNDERGRAD", "bachelor": "UNDERGRAD", "masters": "MASTERS",
    "master": "MASTERS", "doctoral": "DOCTORAL", "phd": "DOCTORAL",
}
APPTYPE_MAP = {
    "신입생": "NEW", "신규": "NEW", "신입": "NEW", "new": "NEW",
    "재학생": "ENROLLED", "재학": "ENROLLED", "enrolled": "ENROLLED",
}
BOOL_MAP = {
    "이수완료": True, "완료": True, "이수": True, "o": True, "y": True, "yes": True,
    "true": True, "1": True,
    "미이수": False, "미완료": False, "x": False, "n": False, "no": False,
    "false": False, "0": False,
}
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_header(h) -> str:
    return (
        str(h or "")
        .strip()
        .lower()
        .replace(" ", "")
        .replace("_", "")
        .replace("-", "")
        .replace("·", "")
        .replace("(%)", "")
    )


def _coerce_str(raw):
    s = str(raw).strip()
    return (s, None) if s else (None, None)


def _coerce_date(raw):
    if isinstance(raw, datetime):
        return raw.date(), None
    if isinstance(raw, date):
        return raw, None
    s = str(raw).strip()
    for fmt in ("%Y-%m-%d", "%Y.%m.%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date(), None
        except ValueError:
            continue
    return None, f"invalid date '{s}' (use YYYY-MM-DD)"


def _coerce_ym(raw):
    if isinstance(raw, (datetime, date)):
        return f"{raw.year:04d}-{raw.month:02d}", None
    s = str(raw).strip().replace(".", "-").replace("/", "-")
    parts = s.split("-")
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        return f"{int(parts[0]):04d}-{int(parts[1]):02d}", None
    return None, f"invalid year-month '{s}' (use YYYY-MM)"


def _coerce_email(raw):
    s = str(raw).strip()
    if not s:
        return None, None
    return (s, None) if _EMAIL_RE.match(s) else (None, f"invalid email '{s}'")


def _coerce_bool(raw):
    if isinstance(raw, bool):
        return raw, None
    s = str(raw).strip()
    if s.lower() in BOOL_MAP:
        return BOOL_MAP[s.lower()], None
    if s in BOOL_MAP:
        return BOOL_MAP[s], None
    return None, f"invalid yes/no value '{s}' (이수완료/미이수)"


def _coerce_int(raw):
    if isinstance(raw, bool):
        return None, f"invalid number '{raw}'"
    if isinstance(raw, int):
        return raw, None
    s = str(raw).strip()
    try:
        return int(float(s)), None
    except ValueError:
        return None, f"invalid number '{s}'"


def _coerce_num(raw):
    """Money/decimal — allows thousands separators (e.g. 4,000,000)."""
    if isinstance(raw, bool):
        return None, f"invalid number '{raw}'"
    if isinstance(raw, (int, float)):
        return Decimal(str(raw)), None
    s = str(raw).strip().replace(",", "")
    try:
        v = Decimal(s)
    except (InvalidOperation, ValueError):
        return None, f"invalid number '{s}'"
    if v < 0:
        return None, f"number must be >= 0 ('{s}')"
    return v, None


_TOPIK_RE = re.compile(r"([1-6])")


def _coerce_topik(raw):
    """TOPIK level 1-6 from '3', '3급', 'TOPIK 3급', 'TOPIK_3', or a number cell."""
    if isinstance(raw, bool):
        return None, "invalid TOPIK level"
    if isinstance(raw, (int, float)):
        v = int(raw)
        return (v, None) if 1 <= v <= 6 else (None, f"TOPIK level out of range '{raw}'")
    s = str(raw).strip()
    m = _TOPIK_RE.search(s)
    if not m:
        return None, f"invalid TOPIK level '{s}' (1-6)"
    return int(m.group(1)), None


def _make_enum_coercer(enum_map, label):
    def _coerce(raw):
        s = str(raw).strip()
        key = s.lower()
        if key in enum_map:
            return enum_map[key], None
        if s in enum_map:
            return enum_map[s], None
        if s.upper() in set(enum_map.values()):
            return s.upper(), None
        allowed = sorted(set(enum_map.values()))
        return None, f"invalid {label} '{s}' (allowed: {', '.join(allowed)})"
    return _coerce


COERCERS: dict[str, Callable] = {
    "str": _coerce_str,
    "date": _coerce_date,
    "ym": _coerce_ym,
    "email": _coerce_email,
    "bool": _coerce_bool,
    "int": _coerce_int,
    "num": _coerce_num,
    "topik": _coerce_topik,
    "enum:STATUS": _make_enum_coercer(STATUS_MAP, "status"),
    "enum:DEGREE": _make_enum_coercer(DEGREE_MAP, "degree_program"),
    "enum:APPTYPE": _make_enum_coercer(APPTYPE_MAP, "applicant_type"),
}


@dataclass
class Column:
    field: str
    required: bool
    kind: str
    aliases: tuple = ()

    def norm_aliases(self) -> set[str]:
        names = {self.field, *self.aliases}
        return {normalize_header(n) for n in names}


@dataclass
class TemplateSpec:
    code: str            # STUDENT_INFO | ILLEGAL_STAY | DROPOUT
    slug: str            # student-info | illegal-stay | dropout
    display: str         # short Korean subject for history rows
    target: str          # target table name
    key: str             # natural key field (student_no)
    match: str           # auto_create | error_if_missing
    columns: list[Column]
    recalc: Optional[str] = None  # None | "illegal_stay" | "dropout"


STUDENT_INFO = TemplateSpec(
    code="STUDENT_INFO",
    slug="student-info",
    display="학생 기본정보",
    target="students",
    key="student_no",
    match="auto_create",
    columns=[
        Column("student_no", True, "str", ("학번", "studentid", "id")),
        Column("name", True, "str", ("이름", "성명")),
        Column("nationality", False, "str", ("국적",)),
        Column("department", False, "str", ("학과",)),
        Column("major", False, "str", ("전공",)),
        Column("degree_program", False, "enum:DEGREE", ("학위과정",)),
        Column("academic_status", False, "enum:STATUS", ("학적상태", "status")),
        Column("admission_ym", False, "ym", ("입학일", "입학년월", "admission")),
        Column("visa_type", False, "str", ("비자유형", "visa")),
        Column("email", False, "email", ("이메일",)),
        Column("phone", False, "str", ("연락처", "전화")),
    ],
)

ILLEGAL_STAY = TemplateSpec(
    code="ILLEGAL_STAY",
    slug="illegal-stay",
    display="불법체류 확인",
    target="illegal_stay_confirmations",
    key="student_no",
    match="error_if_missing",
    recalc="illegal_stay",
    columns=[
        Column("student_no", True, "str", ("학번", "studentid", "id")),
        Column("confirmed_date", True, "date", ("확인일", "확정일", "확정일자", "date")),
        Column("reason", False, "str", ("사유", "유형")),
        Column("source", False, "str", ("출처", "담당자", "staff")),
    ],
)

DROPOUT = TemplateSpec(
    code="DROPOUT",
    slug="dropout",
    display="중도탈락 현황",
    target="dropout_records",
    key="student_no",
    match="error_if_missing",
    recalc="dropout",
    columns=[
        Column("student_no", True, "str", ("학번", "studentid", "id")),
        Column("dropout_date", True, "date", ("탈락일", "중도탈락일", "date")),
        Column("dropout_type", False, "str", ("탈락유형", "유형", "type")),
        Column("reason", False, "str", ("탈락사유", "사유", "reason")),
    ],
)

LAW_EDU = TemplateSpec(
    code="LAW_EDU",
    slug="law-education",
    display="한국법령교육 이수",
    target="law_education_completions",
    key="student_no",
    match="error_if_missing",
    recalc="law_education",
    columns=[
        Column("student_no", True, "str", ("학번", "studentid", "id")),
        Column("completed", True, "bool", ("이수여부", "이수", "completed", "status")),
        Column("education_date", False, "date", ("교육일", "이수일", "date")),
        Column("education_hours", False, "int", ("교육시간", "시간", "hours")),
    ],
)

TUITION = TemplateSpec(
    code="TUITION",
    slug="tuition",
    display="등록금·장학금",
    target="tuition_records",
    key="student_no",
    match="error_if_missing",
    recalc="tuition",
    columns=[
        Column("student_no", True, "str", ("학번", "studentid", "id")),
        Column("tuition_paid", True, "num", ("등록금납입액", "등록금", "tuitionpaid", "paid")),
        Column("scholarship", False, "num", ("장학금수혜액", "장학금", "scholarship")),
        Column("semester", False, "str", ("학기", "semester")),
    ],
)

TOPIK = TemplateSpec(
    code="TOPIK",
    slug="topik",
    display="TOPIK 성적",
    target="topik_scores",
    key="student_no",
    match="error_if_missing",
    recalc="language",
    columns=[
        Column("student_no", True, "str", ("학번", "studentid", "id")),
        Column("applicant_type", True, "enum:APPTYPE", ("구분", "신규재학", "신입재학", "type")),
        Column("topik_level", True, "topik", ("topik등급", "등급", "topik", "level", "grade")),
        Column("test_date", False, "date", ("취득일", "시험일", "date")),
        Column("test_type", False, "str", ("시험종류", "종류", "testtype")),
    ],
)

SPECS_BY_SLUG: dict[str, TemplateSpec] = {
    STUDENT_INFO.slug: STUDENT_INFO,
    ILLEGAL_STAY.slug: ILLEGAL_STAY,
    DROPOUT.slug: DROPOUT,
    LAW_EDU.slug: LAW_EDU,
    TUITION.slug: TUITION,
    TOPIK.slug: TOPIK,
}


def resolve_spec(slug: str) -> Optional[TemplateSpec]:
    return SPECS_BY_SLUG.get(slug)
