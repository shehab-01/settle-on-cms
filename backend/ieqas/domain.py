"""Enumerations shared by models, calculations and uploads.

These are vocabularies, not thresholds: every number that decides a judgment lives in ``rule_configs``.
"""

from enum import StrEnum

COURSE_DEGREE = "degree"
WILDCARD = "*"


class Track(StrEnum):
    NEW = "new"  # 신규인증
    MONITORING = "monitoring"  # 모니터링 (인증 유지)
    SURVEY = "survey"  # 실태조사


class SchoolType(StrEnum):
    UNIV4 = "univ4"  # 4년제 대학
    COLLEGE = "college"  # 전문대학
    GRAD_UNIV = "grad_univ"  # 대학원대학


class ProgramLevel(StrEnum):
    UNDERGRAD = "학부"
    ASSOCIATE = "전문학사"
    MASTER = "석사"
    DOCTOR = "박사"
    INTEGRATED = "석박사통합"
    PRO_TECH_MASTER = "전문기술석사"


class AdmissionKind(StrEnum):
    FRESHMAN = "신입"
    TRANSFER = "편입"
    READMISSION = "재입학"


class EntryTrack(StrEnum):
    KO_GENERAL = "한국어 비예체능"
    KO_ARTS = "한국어 예체능"
    ENGLISH = "영어트랙"


class EnrollmentStatus(StrEnum):
    ENROLLED = "재학"
    LEAVE = "휴학"
    WITHDRAWN = "자퇴"
    EXPELLED = "제적"
    GRADUATED = "졸업"
    COMPLETED = "수료"


class Stage(StrEnum):
    BEFORE = "before"  # 소명 전
    AFTER = "after"  # 소명 후


class Indicator(StrEnum):
    ILLEGAL_STAY = "illegal_stay"
    TUITION = "tuition"
    LAW_EDU = "law_edu"
    DROPOUT = "dropout"
    LANG_NEW = "lang_new"
    LANG_ENROLLED = "lang_enrolled"
    VIDEO30 = "video30"


class TestFamily(StrEnum):
    TOPIK = "TOPIK"
    TOEFL_PBT = "TOEFL_PBT"
    TOEFL_CBT = "TOEFL_CBT"
    TOEFL_IBT = "TOEFL_IBT"
    IELTS = "IELTS"
    CEFR = "CEFR"
    TEPS = "TEPS"
    NEW_TEPS = "NEW_TEPS"
    KIIP = "KIIP"  # 사회통합프로그램 — 소명 ③
    SEJONG = "SEJONG"  # 세종학당 — 소명 ④
    NONE = "NONE"  # 미취득


ENGLISH_TESTS = frozenset(
    {
        TestFamily.TOEFL_PBT,
        TestFamily.TOEFL_CBT,
        TestFamily.TOEFL_IBT,
        TestFamily.IELTS,
        TestFamily.CEFR,
        TestFamily.TEPS,
        TestFamily.NEW_TEPS,
    }
)

# CEFR is an ordinal scale; the threshold level itself comes from rule_configs.
CEFR_ORDER = ("A1", "A2", "B1", "B2", "C1", "C2")

ENGLISH_TEST_LABELS = {
    TestFamily.TOEFL_PBT: "TOEFL (PBT)", TestFamily.TOEFL_CBT: "TOEFL (CBT)", TestFamily.TOEFL_IBT: "TOEFL (iBT)",
    TestFamily.IELTS: "IELTS", TestFamily.CEFR: "CEFR", TestFamily.TEPS: "TEPS", TestFamily.NEW_TEPS: "NEW TEPS",
}


class Judgment(StrEnum):
    MET = "met"  # 충족
    NOT_MET = "not_met"  # 미충족
    POOR = "poor"  # 부실 (실태조사)
    NOT_POOR = "not_poor"  # 부실 아님


class ResultStatus(StrEnum):
    OK = "ok"
    NOT_COMPUTABLE = "not_computable"  # 산출 불가 (분모 0)
    EXCLUDED = "excluded"  # 지표 제외 (예: 대학원만 있는 4년제, 신규)
    MISSING_INPUT = "missing_input"  # 입력 누락


# 17 시·도 (설정 화면 선택지; 수도권 여부는 rule REGION_CAPITAL이 정한다).
SIDO = (
    "서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시", "세종특별자치시",
    "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도", "전라남도", "경상북도", "경상남도", "제주특별자치도",
)


# 소명 code tables (WO-08). 신입 ①~⑩ and 재학 ①~⑨ number differently (U-07); 중도탈락 C-1 소명내용 is 1~3.
# Labels only: what a code does in a calculation is set in rule_configs (LANG_CAP_CODE, LANG_NEW_COUNTRY_CODE, ...).
CLAIM_CODES: dict[str, dict[int, str]] = {
    "lang_new": {
        1: "TOPIK 2급 + 300시간 이상 한국어 연수",
        2: "TOPIK 2급 → 입학 후 3급 취득 + 120시간 연수",
        3: "사회통합프로그램 3단계 또는 사전평가 61점 이상 (전문대·예체능 2단계 또는 41점 이상)",
        4: "세종학당 중급1 (전문대·예체능 초급2)",
        5: "국내대학 부설 어학연수기관 1년 이상 + 자체평가 (대학·대학원 TOPIK 3급, 전문대·예체능 2급 수준, 상한 적용)",
        6: "국내 학교 졸업",
        7: "영어트랙 간주 (증빙서류를 기한 내 제출해야 인정, 기한 미준수 시 불인정)",
        8: "영어로 수업하는 학교 졸업",
        9: "영어권 국가 (영어권 칸, 위원회 심의 대상)",
        10: "기타 (위원회 심의 대상)",
    },
    "lang_enrolled": {
        1: "일정기준 충족: TOPIK 4급(전문대·예체능 3급)을 취득하지 못한 경우 "
           "(필요점수 90% 이상 · 출석 90% 이상 · 평균학점 C 이상)",
        2: "신입생 제외 충족률 (신입생을 분모에서 제외)",
        3: "사회통합프로그램 4단계 또는 사전평가 81점 이상 (전문대·예체능 3단계 또는 61점 이상)",
        4: "세종학당 중급2 (전문대·예체능 중급1)",
        5: "국내 학교 졸업",
        6: "영어트랙 간주 (증빙서류를 기한 내 제출해야 인정, 기한 미준수 시 불인정)",
        7: "영어로 수업하는 학교 졸업",
        8: "영어권 국가 (위원회 심의 대상)",
        9: "기타 (위원회 심의 대상)",
    },
    "dropout": {
        1: "2학기 미만 수료자",
        2: "편입·재입학 (국내 타 대학 재학)",
        3: "기타 (위원회 심의 대상)",
    },
}

# 소명 사유 of 등록금 and 법령교육 (WO-V2, V3; decision #129). The 등록금 list is provisional until 재단 answers F-1.
ROW_CLAIM_REASONS: dict[str, dict[int, str]] = {
    "tuition": {
        1: "기준일 이후 납부",
        2: "분할납부 완납",
        3: "복학자",
        4: "기타",
    },
    "law_edu": {
        1: "입학 전 이수",
        2: "사회통합프로그램 5단계 이상",
        3: "조기적응프로그램",
        4: "기타",
    },
}
ROW_CLAIM_OTHER = 4  # 기타: the memo is required
LAW_BEFORE_ADMISSION = 1  # needs a completed education with the required topic; its 교육시간·평가 기간 are not checked
LAW_OTHER_PROGRAMS = (2, 3)  # accepted in place of the school's own education, whatever the row says
LAW_DIRECT_REASONS = (LAW_BEFORE_ADMISSION, *LAW_OTHER_PROGRAMS)


def claim_label(indicator: str, reason: int | None) -> str | None:
    return ROW_CLAIM_REASONS[indicator].get(reason) if reason is not None else None


# Indicators whose 소명 rows are entered on the 소명 screen; 등록금·법령교육 소명자 come from forms (6)·(7) 비고.
CLAIM_EDITABLE = ("lang_new", "lang_enrolled", "dropout")
CLAIM_SOURCE_UPLOAD, CLAIM_SOURCE_MANUAL = "upload", "manual"
CLAIM_HIDDEN = "hidden"  # status of a 소명 whose student left the roster with an undo (WO-U5): kept, not used

# Letter grades in order, for "평균학점 C 이상" (재학 소명 ①); the minimum letter is in rule_configs.
GRADE_LETTERS = ("F", "D", "D+", "C", "C+", "B", "B+", "A", "A+")
