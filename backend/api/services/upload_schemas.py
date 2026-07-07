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
COMPETENCY_MAP = {
    "topik": "TOPIK",
    "kiip": "KIIP", "사회통합프로그램": "KIIP",
    "sejong": "SEJONG", "세종학당": "SEJONG", "세종": "SEJONG",
    "toefl": "TOEFL", "ibt": "TOEFL",
    "lang_prog": "LANG_PROG", "langprog": "LANG_PROG", "자체프로그램": "LANG_PROG",
    "대학자체언어프로그램": "LANG_PROG",
}
BOOL_MAP = {
    "이수완료": True, "완료": True, "이수": True, "o": True, "y": True, "yes": True,
    "true": True, "1": True, "확정": True, "○": True, "통보": True, "등록": True,
    "포함": True, "○(포함)": True,
    "미이수": False, "미완료": False, "x": False, "n": False, "no": False,
    "false": False, "0": False, "미확정": False, "미납": False, "미통보": False,
    "미포함": False, "-": False, "x(미포함)": False, "×(미포함)": False, "×": False,
}
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_header(h) -> str:
    # \n and / appear inside the official IEQAS v3 sheet headers
    # (e.g. "student_id\n(학번)", "인정등급/\n이수단계", "강사/기관").
    return (
        str(h or "")
        .strip()
        .lower()
        .replace("\r", "")
        .replace("\n", "")
        .replace(" ", "")
        .replace("_", "")
        .replace("-", "")
        .replace("·", "")
        .replace("/", "")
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
    # bare year (official 입학연도 = "2024") -> YYYY-01
    if len(parts) == 1 and parts[0].isdigit() and len(parts[0]) == 4:
        return f"{int(parts[0]):04d}-01", None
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
    "enum:COMPETENCY": _make_enum_coercer(COMPETENCY_MAP, "competency_type"),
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
        Column("student_no", True, "str", ("학번", "studentid", "studentid(학번)", "id")),
        Column("name", True, "str", ("이름", "성명")),
        Column("name_en", False, "str", ("성명영문", "성명(영문)", "영문명", "nameen")),
        Column("nationality", False, "str", ("국적",)),
        Column("nationality_code", False, "str", ("국적코드", "국적코드iso", "국적코드(iso)", "iso")),
        Column("department", False, "str", ("학과",)),
        Column("major", False, "str", ("전공",)),
        Column("grade_year", False, "int", ("학년", "grade", "year")),
        Column("degree_program", False, "enum:DEGREE", ("학위과정",)),
        Column("academic_status", False, "enum:STATUS", ("학적상태", "재학상태", "status")),
        Column("admission_ym", False, "ym", ("입학일", "입학년월", "입학연도", "admission")),
        Column("visa_type", False, "str", ("비자유형", "visa")),
        Column("advisor_professor", False, "str", ("담당교수", "지도교수", "advisor", "professor")),
        Column("staff_manager", False, "str", ("담당자", "담당", "manager")),
        Column("email", False, "email", ("이메일",)),
        Column("phone", False, "str", ("연락처", "전화")),
        Column("note", False, "str", ("비고", "note", "remark")),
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
        Column("student_no", True, "str", ("학번", "studentid", "studentid(학번)", "id")),
        Column("confirmed_date", True, "date", ("불법체류확인일", "확인일", "확정일", "확정일자", "date")),
        Column("confirmed", True, "bool", ("불법체류확정여부", "확정여부", "확정")),
        Column("notified", False, "bool", ("출입국기관통보여부", "통보여부", "통보")),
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
        Column("student_no", True, "str", ("학번", "studentid", "studentid(학번)", "id")),
        Column("dropout_date", True, "date", ("탈락일", "탈락일자", "중도탈락일", "date")),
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
        Column("student_no", True, "str", ("학번", "studentid", "studentid(학번)", "id")),
        Column("completed", True, "bool", ("이수여부", "이수", "completed", "status")),
        Column("session_no", False, "str", ("차수", "회차", "회차(03시트)", "session", "sessionno")),
        Column("education_date", False, "date", ("이수일자", "교육일", "이수일", "date")),
        Column("education_hours", False, "int", ("교육시간", "시간", "hours")),
    ],
)

# 한국법령교육 운영현황 (official sheet 03) — session-level, keyed on 차수 (not a
# student). match="standalone": no student-existence check.
LAW_SESSION = TemplateSpec(
    code="LAW_SESSION",
    slug="law-session",
    display="한국법령교육 운영현황",
    target="law_education_sessions",
    key="session_no",
    match="standalone",
    recalc=None,  # sessions alone have nothing to count; the roster upload recalcs
    columns=[
        Column("session_no", True, "str", ("차수", "회차", "session", "sessionno")),
        Column("education_date", False, "date", ("교육일자", "교육일", "date")),
        Column("hours", False, "int", ("교육시간", "교육시간(h)", "시간", "hours")),
        Column("topic", False, "str", ("교육주제", "주제", "topic")),
        Column("mandatory_included", True, "bool", ("필수주제포함여부", "필수주제포함", "필수주제")),
        Column("instructor", False, "str", ("강사기관", "강사", "기관", "instructor")),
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
        Column("student_no", True, "str", ("학번", "studentid", "studentid(학번)", "id")),
        Column("registered", False, "bool", ("등록여부", "등록")),
        Column("tuition_paid", True, "num", ("등록금납입액", "등록금납입액(원)", "등록금", "tuitionpaid", "paid")),
        Column("scholarship", False, "num", ("장학금수혜액", "장학금수혜액(원)", "장학금", "scholarship")),
        # 실질적 생활비 지원 금액 (기숙사비 대납 등) — 장학금에 포함해 적었더라도 이
        # 몫은 편람상 장학금이 아니므로 순등록금 차감에서 제외된다.
        Column("living_support", False, "num", ("생활비지원액", "생활비지원액(원)", "실질적생활비지원", "생활비지원", "기숙사비대납")),
        Column("semester", False, "str", ("학기", "semester")),
    ],
)

TOPIK = TemplateSpec(
    code="TOPIK",
    slug="topik",
    display="공인언어능력",
    target="topik_scores",
    key="student_no",
    match="error_if_missing",
    recalc="language",
    columns=[
        Column("student_no", True, "str", ("학번", "studentid", "studentid(학번)", "id")),
        Column("applicant_type", True, "enum:APPTYPE", ("구분", "구분(신입재학)", "신규재학", "신입재학", "type")),
        Column("competency_type", False, "enum:COMPETENCY", ("인정유형", "competencytype", "competencytype(topikkiiplangprog)", "competency", "유형")),
        Column("topik_level", False, "topik", ("topik등급", "등급", "topik", "level", "grade")),
        Column("recognized_level", False, "str", ("인정등급", "이수단계", "인정등급이수단계")),
        Column("test_date", False, "date", ("취득일", "시험일", "date")),
        Column("test_type", False, "str", ("시험종류", "종류", "testtype")),
    ],
)

VISA = TemplateSpec(
    code="VISA",
    slug="visa",
    display="체류만료일·비자",
    target="visa_records",
    key="student_no",
    match="error_if_missing",
    recalc=None,  # feeds the roster/expiry screens, not a certification indicator
    columns=[
        Column("student_no", True, "str", ("학번", "studentid", "studentid(학번)", "id")),
        Column("visa_type", False, "str", ("비자유형", "비자", "visa")),
        Column("expiry_date", True, "date", ("체류만료일", "만료일", "expirydate", "expiry")),
        Column("issue_date", False, "date", ("발급일", "issuedate")),
    ],
)

ATTENDANCE = TemplateSpec(
    code="ATTENDANCE",
    slug="attendance",
    display="출석률",
    target="attendance_records",
    key="student_no",
    match="error_if_missing",
    recalc=None,  # feeds future dropout early-warning / risk scoring
    columns=[
        Column("student_no", True, "str", ("학번", "studentid", "studentid(학번)", "id")),
        Column("attendance_rate", True, "num", ("출석률", "attendancerate", "rate")),
        Column("semester", False, "str", ("학기", "semester")),
    ],
)

SPECS_BY_SLUG: dict[str, TemplateSpec] = {
    STUDENT_INFO.slug: STUDENT_INFO,
    ILLEGAL_STAY.slug: ILLEGAL_STAY,
    DROPOUT.slug: DROPOUT,
    LAW_EDU.slug: LAW_EDU,
    LAW_SESSION.slug: LAW_SESSION,
    TUITION.slug: TUITION,
    TOPIK.slug: TOPIK,
    VISA.slug: VISA,
    ATTENDANCE.slug: ATTENDANCE,
}


def resolve_spec(slug: str) -> Optional[TemplateSpec]:
    return SPECS_BY_SLUG.get(slug)
