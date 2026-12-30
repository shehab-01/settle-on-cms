"""Cell parsers for the upload forms. Each raises ``ValueError`` with a message shown on the preview row."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from ieqas.core.terms import normalize_term
from ieqas.core.topik import topik_grade
from ieqas.domain import (
    CLAIM_CODES,
    GRADE_LETTERS,
    AdmissionKind,
    EnrollmentStatus,
    EntryTrack,
    ProgramLevel,
    TestFamily,
)

_DATE = re.compile(r"^\s*(\d{4})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})\s*일?\s*(?:0{1,2}:00(?::00)?)?\s*$")
_DATE_COMPACT = re.compile(r"^\s*(\d{4})(\d{2})(\d{2})\s*$")
_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"
YES = {"Y", "YES", "예", "O", "TRUE", "1", "있음", "포함", "이수", "해당"}
NO = {"N", "NO", "아니오", "X", "FALSE", "0", "없음", "미포함", "미이수", "해당없음", "-"}


def text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    s = str(value).strip()
    return s or None


def to_date(value) -> date | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    m = _DATE.match(s) or _DATE_COMPACT.match(s)
    if not m:
        raise ValueError(f"날짜 형식이 아닙니다: {s} (yyyy-mm-dd)")
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError as exc:
        raise ValueError(f"없는 날짜입니다: {s}") from exc


def to_decimal(value) -> Decimal | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        raise ValueError("숫자가 아닙니다")
    if isinstance(value, float):
        value = repr(value)
    try:
        return Decimal(str(value).replace(",", "").replace("원", "").strip())
    except InvalidOperation as exc:
        raise ValueError(f"숫자가 아닙니다: {value}") from exc


def to_int(value) -> int | None:
    number = to_decimal(value)
    if number is None:
        return None
    if number != number.to_integral_value():
        raise ValueError(f"정수가 아닙니다: {value}")
    return int(number)


def to_minutes(value) -> int | None:
    """'60', '60분', '1시간', '1시간 30분'."""
    s = text(value)
    if s is None:
        return None
    m = re.fullmatch(r"(?:(\d+)\s*시간)?\s*(?:(\d+)\s*분)?", s)
    if m and (m.group(1) or m.group(2)):
        return int(m.group(1) or 0) * 60 + int(m.group(2) or 0)
    return to_int(s)


def to_bool(value, default: bool | None = None) -> bool | None:
    s = text(value)
    if s is None:
        return default
    key = s.upper()
    if key in YES:
        return True
    if key in NO:
        return False
    raise ValueError(f"Y 또는 N으로 입력하세요: {s}")


def to_term(value) -> str | None:
    s = text(value)
    if s is None:
        return None
    term = normalize_term(s)
    if term is None:
        raise ValueError(f"연도/학기 형식이 아닙니다: {s} (예: 2025년도 2학기)")
    return term


def to_program_level(value) -> str | None:
    s = text(value)
    if s is None:
        return None
    s = s.replace(" ", "")
    aliases = {"학사": ProgramLevel.UNDERGRAD, "석·박사통합": ProgramLevel.INTEGRATED, "석박사": ProgramLevel.INTEGRATED,
               "통합": ProgramLevel.INTEGRATED}
    if s in aliases:
        return aliases[s]
    if s == "대학원대학":
        raise ValueError("대학원대학은 학교유형입니다. 과정구분에는 석사·박사·석박사통합을 입력하세요")
    if s in {v.value for v in ProgramLevel}:
        return s
    raise ValueError(f"과정구분 값이 아닙니다: {s} ({', '.join(v.value for v in ProgramLevel)})")


def to_admission_kind(value) -> str | None:
    s = text(value)
    if s is None:
        return None
    s = re.sub(r"(학|생)$", "", s.replace(" ", ""))
    if s in {v.value for v in AdmissionKind}:
        return s
    raise ValueError(f"입학구분 값이 아닙니다: {value} (신입·편입·재입학)")


def to_entry_track(value) -> str | None:
    """'1', '1.한국어트랙-비예체능계열', '1 한국어-비예체능', '한국어 예체능', '3.영어트랙'."""
    s = text(value)
    if s is None:
        return None
    compact = s.replace(" ", "")
    if compact.startswith("1") or ("한국어" in compact and "비예체능" in compact):
        return EntryTrack.KO_GENERAL
    if compact.startswith("2") or ("한국어" in compact and "예체능" in compact):
        return EntryTrack.KO_ARTS
    if compact.startswith("3") or "영어" in compact:
        return EntryTrack.ENGLISH
    raise ValueError(f"입학유형 값이 아닙니다: {s} (1.한국어트랙-비예체능계열, 2.한국어트랙-예체능계열, 3.영어트랙)")


def to_status(value) -> str | None:
    s = text(value)
    if s is None:
        return None
    s = s.replace(" ", "")
    aliases = {"제적(미등록)": EnrollmentStatus.EXPELLED, "미등록": EnrollmentStatus.EXPELLED,
               "미복학": EnrollmentStatus.EXPELLED, "수료생": EnrollmentStatus.COMPLETED}
    if s in aliases:
        return aliases[s]
    if s in {v.value for v in EnrollmentStatus}:
        return s
    raise ValueError(f"학적상태 값이 아닙니다: {s} ({', '.join(v.value for v in EnrollmentStatus)})")


def to_claim_code(value) -> int | None:
    """'5', '⑤', '⑤-① 국내대학 부설…', '5번'."""
    s = text(value)
    if s is None:
        return None
    if s[0] in _CIRCLED:
        return _CIRCLED.index(s[0]) + 1
    m = re.match(r"\s*(\d+)", s)
    if not m:
        raise ValueError(f"소명 코드가 아닙니다: {s}")
    return int(m.group(1))


_DROPOUT_CLAIM_WORDS = (("2학기", 1), ("수료", 1), ("편입", 2), ("재입학", 2), ("기타", 3))


def to_dropout_claim(value) -> int | None:
    """C-1 소명내용: '1', '1. 2학기 미만 수료자', '편입·재입학', '기타'."""
    s = text(value)
    if s is None:
        return None
    m = re.match(r"\s*(\d+)", s)
    if m:
        code = int(m.group(1))
    elif s[0] in _CIRCLED:
        code = _CIRCLED.index(s[0]) + 1
    else:
        code = next((c for word, c in _DROPOUT_CLAIM_WORDS if word in s), None)
    if code not in CLAIM_CODES["dropout"]:
        raise ValueError(f"소명내용은 1(2학기 미만 수료자)·2(편입·재입학)·3(기타)입니다: {s}")
    return code


def to_percent(value) -> Decimal | None:
    """'92.5', '92.5%', 0.925 is not guessed: a rate is written in percent (0~100)."""
    if isinstance(value, str):
        value = value.replace("%", "")
    number = to_decimal(value)
    if number is not None and not (0 <= number <= 100):
        raise ValueError(f"0~100 사이의 백분율이 아닙니다: {value}")
    return number


_LETTER_ALIASES = {"A0": "A", "B0": "B", "C0": "C", "D0": "D"}
GPA_MAX = Decimal("4.5")


def to_gpa(value) -> str | None:
    """평균학점: a number up to 4.5 (kept as text) or a letter A+~F. The calculation compares either with C."""
    s = text(value)
    if s is None:
        return None
    letter = _LETTER_ALIASES.get(s.upper().replace(" ", ""), s.upper().replace(" ", ""))
    if letter in GRADE_LETTERS:
        return letter
    try:
        number = to_decimal(value)
    except ValueError:
        number = None
    if number is None or not (0 <= number <= GPA_MAX):
        raise ValueError(f"평균학점은 0~4.5 숫자 또는 A+~F입니다: {s}")
    return format(number.normalize(), "f")


_TESTS = (  # (pattern on the compact upper-case text, family); order matters (NEW TEPS before TEPS, IBT before TOEFL)
    (r"미취득|없음|NONE", TestFamily.NONE),
    (r"TOPIK|토픽|한국어능력시험", TestFamily.TOPIK),
    (r"NEWTEPS|뉴텝스|NEW-TEPS", TestFamily.NEW_TEPS),
    (r"TEPS|텝스", TestFamily.TEPS),
    (r"IBT", TestFamily.TOEFL_IBT),
    (r"CBT", TestFamily.TOEFL_CBT),
    (r"TOEFL|토플|PBT", TestFamily.TOEFL_PBT),
    (r"IELTS|아이엘츠", TestFamily.IELTS),
    (r"CEFR", TestFamily.CEFR),
    (r"KIIP|사회통합", TestFamily.KIIP),
    (r"세종|SEJONG", TestFamily.SEJONG),
)


def parse_test(value) -> tuple[str, str | None, Decimal | None] | None:
    """'TOPIK 5급' → (TOPIK, '5급', None); 'TOPIK 185' (points) has no 급;
    'TOEFL IBT 72' → (TOEFL_IBT, None, 72); 'CEFR B2' → (CEFR, 'B2', None)."""
    s = text(value)
    if s is None:
        return None
    compact = s.upper().replace(" ", "")
    for pattern, family in _TESTS:
        if re.search(pattern, compact):
            break
    else:
        raise ValueError(f"시험명을 알 수 없습니다: {s}")
    grade = score = None
    if family == TestFamily.TOPIK:
        level = topik_grade(s)
        grade = f"{level}급" if level else None
    elif family == TestFamily.CEFR:
        m = re.search(r"\b([ABC][12])\b", s.upper())
        grade = m.group(1) if m else None
    elif family not in (TestFamily.NONE, TestFamily.KIIP, TestFamily.SEJONG):
        m = re.search(r"(\d+(?:\.\d+)?)\s*점?\s*$", s)
        score = Decimal(m.group(1)) if m else None
    return family, grade, score
