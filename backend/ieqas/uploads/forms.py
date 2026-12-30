"""Upload form definitions (WO-02, WO §6): columns, header aliases, parsers and row checks.

Forms (1) 학생 기본정보, (2) 공인언어능력, (5) 불법체류 확인, (6) 등록금·장학금, (7) 법령교육 이수,
(9) 법령교육 운영현황. Form (10) 내국인 집계 and (11) 공시값 are entered on screens (JSON APIs).
The matching key is 학번. Contact details in the old form (1) (연락처, 이메일, 지도교수) are not stored.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml

from ieqas.core.topik import topik_grade
from ieqas.domain import CLAIM_CODES, EnrollmentStatus, TestFamily
from ieqas.uploads import values as V


@dataclass(frozen=True)
class Column:
    key: str
    header: str
    aliases: tuple[str, ...] = ()
    parse: Callable = V.text
    required: bool = False
    example: object = None
    choices: tuple[str, ...] = ()  # data validation list in the downloadable template
    help: str = ""
    note: str = ""  # when the column is required although it has no * (WO-H11): in the blank form's header and the card
    # Wide layout (X-02): the second semester's copy of column ``wide_of`` on the same row (호남대: From·To 학기).
    wide_of: str | None = None
    in_template: bool = True  # False: read when present (old or wide files) but left out of the blank form


@dataclass(frozen=True)
class FormSpec:
    code: str
    title: str
    columns: tuple[Column, ...]
    description: str = ""
    check: Callable[[dict], list[str]] | None = None  # extra row checks → errors
    warn: Callable[[dict], list[str]] | None = None  # row warnings (do not block confirm)
    unique: tuple[str, ...] = ()
    notes: list[str] = field(default_factory=list)

    def column(self, key: str) -> Column:
        return next(c for c in self.columns if c.key == key)


FORM_YEAR = 2026  # the 평가연도 the texts below are written for; ``for_year`` moves them
_YEAR_TEXT = re.compile(r"(?<!\d)(20)?(\d\d)(?=년도|\.\d+\.\d|-\d\d-\d\d|\d{5}$)")


def _move(value, years: int):
    if isinstance(value, tuple):
        return tuple(_move(v, years) for v in value)
    if not isinstance(value, str):
        return value
    return _YEAR_TEXT.sub(lambda m: f"{m[1] or ''}{int(m[2]) + years:02d}", value)


YN = ("Y", "N")
TERMS = ("2025년도 2학기", "2026년도 1학기")


def for_year(spec: "FormSpec", year: int) -> "FormSpec":
    """The form's description, examples and 학기 choices for another 평가연도 ("2025년도 2학기", "2025.3.1", 학번)."""
    if year == FORM_YEAR:
        return spec
    n = year - FORM_YEAR
    return replace(spec, description=_move(spec.description, n), columns=tuple(
        replace(c, example=_move(c.example, n), choices=_move(c.choices, n), help=_move(c.help, n))
        for c in spec.columns))


def _student_checks(row: dict) -> list[str]:
    errors = []
    if row.get("enrollment_status") not in (None, EnrollmentStatus.ENROLLED) and row.get("status_changed_on") is None:
        errors.append("재학이 아닌 학생은 학적변동일이 필요합니다")
    return errors


def _student_warnings(row: dict) -> list[str]:
    if row.get("admission_date") is None:
        return ["입학일이 없어 입학학기 시작일(3.1/9.1)로 봅니다"]
    return []


def _language_checks(row: dict) -> list[str]:
    errors = []
    if row.get("test") is None and row.get("claim_code") is None:
        errors.append("언어능력시험 또는 소명 코드 중 하나는 있어야 합니다")
    if row.get("claim_code") is not None and row.get("scope") is None:
        errors.append("소명 코드가 있으면 구분(신입/재학)이 필요합니다")
    elif row.get("claim_code") is not None:
        table = CLAIM_CODES["lang_new" if row["scope"] == "신입" else "lang_enrolled"]
        if row["claim_code"] not in table:
            errors.append(f"{row['scope']} 소명 코드는 1~{max(table)}입니다: {row['claim_code']}")
    test = row.get("test")
    if test is not None:
        family, grade, score = test
        if family not in (TestFamily.NONE, TestFamily.TOEFL_IBT) and row.get("test_date") is None:
            errors.append("성적취득일자가 필요합니다")
        written = grade or row.get("grade")
        if family in (TestFamily.TOPIK, TestFamily.CEFR) and written is None:
            errors.append("등급(예: TOPIK 4급, CEFR B2)이 필요합니다. 점수만으로는 등급을 정하지 않습니다")
        elif family == TestFamily.TOPIK and topik_grade(written) is None:
            errors.append(f"TOPIK 등급(1~6급)을 읽을 수 없습니다: {written} (예: 4급)")
        if family not in (TestFamily.TOPIK, TestFamily.CEFR, TestFamily.NONE, TestFamily.KIIP, TestFamily.SEJONG) \
                and score is None and row.get("score") is None:
            errors.append("점수가 필요합니다")
    return errors


def _language_warnings(row: dict) -> list[str]:
    if row.get("test") is not None and row["test"][0] == TestFamily.TOEFL_IBT and row.get("test_date") is None:
        return ["성적취득일자(응시일)가 없어 점수로 iBT 구·신 기준을 고릅니다. 입학 전 응시인지 확인하세요"]
    return []


def _scope(value) -> str | None:
    s = V.text(value)
    if s is None:
        return None
    if "신입" in s or "편입" in s:
        return "신입"
    if "재학" in s:
        return "재학"
    raise ValueError(f"구분은 신입 또는 재학입니다: {s}")


def _tuition_warnings(row: dict) -> list[str]:
    warnings = []
    if row.get("legacy_paid_header"):
        warnings.append("'등록금납입액' 열을 고지액(감면 전)으로 읽었습니다")
    if (row.get("scholarship_amount") or 0) > 0 and row.get("scholarship_type") is None:
        warnings.append("장학금 구분이 없어 장학금이 반영되지 않습니다")
    return warnings


def _dropout_claim_warnings(row: dict) -> list[str]:
    if row.get("claim_code") == max(CLAIM_CODES["dropout"]) and not row.get("other_reason"):
        return ["소명내용 3(기타)은 기타사유를 적어야 위원회가 심의할 수 있습니다"]
    return []


def _law_program_checks(row: dict) -> list[str]:
    return [] if (row.get("minutes") or 0) > 0 else ["교육시간(분)은 0보다 커야 합니다"]


FORMS: dict[str, FormSpec] = {
    "1": FormSpec(
        "1", "학생 기본정보",
        description="2025.3.1 이후 재적한 학위과정 외국인 유학생 전원(졸업·자퇴 포함)과 학적변동일. "
                    "미입국 온라인 수업 학생도 모수에 포함",
        columns=(
            Column("student_no", "학번", ("학번",), required=True, example="202600001"),
            Column("name", "성명", ("성명", "이름", "학생성명"), required=True, example="홍길동"),
            Column("name_en", "영문명", ("영문명", "영문성명")),
            Column("nationality", "국적", ("국적",), example="베트남"),
            Column("nationality_code", "국적코드", ("국적코드", "국적코드(ISO)")),
            Column("department", "학과", ("학과", "학과명", "계열(학과)", "소속"), example="경영학과"),
            Column("field_group", "계열", ("계열",), help="비우면 학과→계열 매핑을 씁니다", example="인문사회"),
            Column("program_level", "과정구분", ("과정구분", "과정"), V.to_program_level, True, "학부",
                   ("학부", "전문학사", "석사", "박사", "석박사통합", "전문기술석사")),
            Column("admission_kind", "입학구분", ("입학구분",), V.to_admission_kind, True, "신입", ("신입", "편입", "재입학")),
            Column("entry_track", "입학유형", ("입학유형",), V.to_entry_track, True, "1.한국어트랙-비예체능계열",
                   ("1.한국어트랙-비예체능계열", "2.한국어트랙-예체능계열", "3.영어트랙")),
            Column("admission_term", "입학학기", ("입학학기", "연도/학기", "입학연도/학기"), V.to_term, True, "2026년도 1학기"),
            Column("admission_date", "입학일", ("입학일", "입학일자"), V.to_date, example="2026-03-02"),
            Column("enrollment_status", "학적상태", ("학적상태", "학적"), V.to_status, True, "재학",
                   ("재학", "휴학", "자퇴", "제적", "졸업", "수료")),
            Column("status_changed_on", "학적변동일", ("학적변동일", "학적변동일자", "변동일"), V.to_date,
                   note="학적상태가 재학이 아니면 학적변동일 필수"),
            Column("english_country", "영어권", ("영어권", "영어권여부", "영어공용어국가"), lambda v: V.to_bool(v, False),
                   example="N", choices=YN, help="영어를 공용어로 쓰는 국가의 학생이면 Y"),
        ),
        check=_student_checks, warn=_student_warnings, unique=("student_no",),
    ),
    "2": FormSpec(
        "2", "공인언어능력",
        description="학생별 언어능력 성적과 소명 코드(신입 ①~⑩, 재학 ①~⑨)",
        columns=(
            Column("student_no", "학번", ("학번",), required=True, example="202600001"),
            Column("name", "성명", ("성명", "이름")),
            Column("scope", "구분", ("구분", "신입/재학"), _scope, example="신입", choices=("신입", "재학")),
            Column("test", "언어능력시험", ("언어능력시험", "시험명", "인정유형"), V.parse_test, example="TOPIK 4급",
                   help="TOPIK n급, TOEFL(PBT)·IBT·CBT 점수, IELTS, CEFR, TEPS, NEW TEPS, 미취득"),
            Column("grade", "등급", ("등급", "인정등급")),
            Column("score", "점수", ("점수",), V.to_decimal),
            Column("test_date", "성적취득일자", ("성적취득일자", "취득일", "취득일자"), V.to_date, example="2025-11-16"),
            Column("claim_code", "소명코드", ("비고(소명자)", "소명코드", "소명유형", "비고"), V.to_claim_code),
            Column("other_reason", "기타 소명사유", ("기타소명사유", "기타 소명사유")),
            Column("evidence_ref", "증빙 ID", ("증빙ID", "증빙")),
        ),
        check=_language_checks, warn=_language_warnings,
    ),
    "4": FormSpec(
        "4", "출석률·평균학점",
        description="재학 소명 ①(일정기준 충족) 확인용: 평가 시점까지 전 학년 출석률(%)과 평균학점",
        columns=(
            Column("student_no", "학번", ("학번",), required=True, example="202400001"),
            Column("name", "성명", ("성명", "이름")),
            Column("attendance_rate", "출석률(%)", ("출석률", "출석률(%)", "출석율", "출석율(%)"), V.to_percent, True, 92.5),
            Column("gpa", "평균학점", ("평균학점", "평균평점", "평점평균", "누적평점"), V.to_gpa, example="3.2",
                   help="숫자(4.5·4.3 만점) 또는 A+~F. C 이상이면 요건 충족"),
            Column("term", "기준 학기", ("기준학기", "학기"), V.to_term, example="2026년도 1학기",
                   help="출석·학점을 집계한 마지막 학기"),
        ),
        unique=("student_no",),
    ),
    "5": FormSpec(
        "5", "불법체류 확인",
        description="내부 관리용입니다. 공식 불법체류율은 법무부가 산정하며 이 값과 다를 수 있습니다",
        columns=(
            Column("student_no", "학번", ("학번",), required=True),
            Column("name", "성명", ("성명", "이름")),
            Column("confirmed_on", "확인일", ("확인일", "확인일자"), V.to_date, True, "2025-11-03"),
            Column("staff", "담당자", ("담당자",)),
        ),
    ),
    "6": FormSpec(
        "6", "등록금·장학금 내역",
        description="학기별 1행, 원 단위. 등록금 총액은 고지금액(장학금 지급 등으로 감면되기 전 고지금액, 단 입학금·전형료 제외)"
                    "입니다. 납부일자는 분할납부한 경우 기준일 내에 완납자만 포함하고, 최종 납부일자만 적습니다",
        columns=(
            Column("student_no", "학번", ("학번",), required=True, example="202600001"),
            Column("name", "성명", ("성명", "이름")),
            Column("semester", "학기", ("학기", "연도/학기"), V.to_term, True, "2025년도 2학기", TERMS),
            Column("billed_amount", "등록금 고지액", ("등록금고지액", "고지액", "등록금고지액(감면전)", "등록금"), V.to_int,
                   True, 4500000),
            Column("legacy_paid", "등록금납입액", ("등록금납입액", "납입액"), V.to_int, in_template=False),
            Column("paid_date", "납부일자", ("납부일자", "납부일", "등록금납부일자"), V.to_date, example="2025-08-25"),
            Column("payment_method", "납부방식", ("납부방식",), example="완납", choices=("완납", "분할", "일부")),
            Column("refunded", "환불여부", ("환불여부", "환불"), lambda v: V.to_bool(v, None), example="N", choices=YN,
                   help="일부라도 환불했으면 Y (산출 제외). 휴학·자퇴는 학생 기본정보의 학적으로 판단합니다"),
            Column("refunded_or_leave", "휴학·자퇴·환불", ("휴학·자퇴·환불", "휴학자퇴환불"),
                   lambda v: V.to_bool(v, False), choices=YN, in_template=False),
            Column("returned_on", "복학일", ("복학일", "복학일자"), V.to_date,
                   help="복학생만. 기준학기 이전에 납부하고 복학했으면 산출에서 제외됩니다"),
            Column("scholarship_amount", "장학금 수혜액", ("장학금수혜액", "장학금액", "장학금"), V.to_int, example=500000),
            Column("scholarship_type", "장학금 구분", ("장학금구분", "장학금종류"), example="성적우수",
                   choices=("교내", "성적우수", "저소득층", "근로", "교직원", "기타", "외국인전형", "교외", "생활비성")),
            Column("scholarship_paid_date", "장학금 입금일자", ("장학금입금일자", "장학금입금일"), V.to_date),
            Column("scholarship_confirmed", "장학금 지급확정", ("장학금지급확정", "지급확정", "장학금확정여부", "장학금확정"),
                   lambda v: V.to_bool(v, None), example="Y", choices=YN, help="지급이 확정되지 않은 장학금은 N (제외)"),
            Column("scholarship_settled", "결산서 반영", ("결산서반영", "결산서반영여부", "교비회계결산서반영"),
                   lambda v: V.to_bool(v, None), example="Y", choices=YN,
                   help="교비회계 결산서에 반영된 장학금이면 Y, 아니면 N (제외)"),
            Column("note", "비고", ("비고", "비고(소명자)"), help="소명자는 '소명' 포함, 기준일 이후 입금 시 지연사유"),
        ),
        warn=_tuition_warnings, unique=("student_no", "semester"),
    ),
    "7": FormSpec(
        "7", "한국법령교육 이수",
        description="학생별 이수 내역. 프로그램ID는 양식 (9)에 있어야 합니다",
        columns=(
            Column("student_no", "학번", ("학번",), required=True, example="202600001"),
            Column("name", "성명", ("성명", "이름")),
            Column("program_id", "프로그램ID", ("프로그램ID", "프로그램id", "차수"), required=True, example="P1"),
            Column("edu_date", "교육일", ("교육일", "교육일자"), V.to_date),
            Column("minutes", "교육시간", ("교육시간",), V.to_minutes),
            Column("completed", "이수여부", ("이수여부", "이수"), V.to_bool, True, "Y", YN),
            Column("recognition_type", "인정구분", ("인정구분",)),
            Column("note", "비고", ("비고", "비고(소명자)"), help="소명자는 '소명' 포함"),
        ),
    ),
    "8": FormSpec(
        "8", "중도탈락 소명자",
        description="C-1 소명자만 입력합니다(탈락자 전체가 아님). 공시와 최종 제출값이 같으면 올리지 않습니다",
        columns=(
            Column("student_no", "학번", ("학번",), required=True, example="202400031"),
            Column("name", "성명", ("성명", "이름")),
            Column("term", "연도/학기", ("연도/학기", "연도학기", "학기"), V.to_term, example="2025년도 1학기",
                   choices=("2025년도 1학기", "2025년도 2학기"), help="25년도 1학기 → 25년도 2학기 순으로 적습니다"),
            Column("dropped_on", "탈락일", ("탈락일", "탈락일자"), V.to_date),
            Column("drop_reason", "탈락사유", ("탈락사유",)),
            Column("claim_code", "소명내용", ("소명내용", "소명코드", "소명유형"), V.to_dropout_claim, True,
                   "1. 2학기 미만 수료자", ("1. 2학기 미만 수료자", "2. 편입·재입학", "3. 기타")),
            Column("other_reason", "기타사유", ("기타사유", "기타 사유")),
            Column("evidence_ref", "증빙 ID", ("증빙ID", "증빙")),
        ),
        warn=_dropout_claim_warnings, unique=("student_no",),
    ),
    "9": FormSpec(
        "9", "한국법령교육 운영현황",
        description="프로그램ID(차수)별 1행: 교육일자, 교육시간(분), 필수주제(성희롱·성매매·가정폭력 법령) 포함 여부",
        columns=(
            Column("program_id", "프로그램ID", ("프로그램ID", "프로그램id", "차수"), required=True, example="P1"),
            Column("name", "교육주제", ("교육주제", "교육명", "프로그램명"), required=True, example="한국법령 이해교육"),
            Column("edu_date", "교육일자", ("교육일자", "교육일"), V.to_date, True, "2025-05-14"),
            Column("minutes", "교육시간", ("교육시간", "교육시간(분)"), V.to_minutes, True, 60),
            Column("topic_required_included", "필수주제 포함", ("필수주제포함여부", "필수주제포함", "필수주제"), V.to_bool,
                   True, "Y", YN),
            Column("main_content", "주요내용", ("주요내용",)),
            Column("instructor", "강사·기관", ("강사기관", "강사", "강사·기관")),
        ),
        check=_law_program_checks, unique=("program_id",),
    ),
}

# Wide layout (WO §6, X-02): 호남대 puts two semesters on one row — From 학기 and To 학기, each with 등록금,
# 납부일자, 장학금액, 입금일자. The From copy reads as the normal column; the To copy is a ``wide_of`` column.
# Other columns (학번, 환불여부, …) are shared by both semesters. Its header has two lines, "From 학기" over the four
# columns, so the names read "From 학기 › 등록금" (reader.two_line_header). "입금일자" is the 장학금's only in this layout.
WIDE_KEYS = {"6": ("semester", "billed_amount", "paid_date", "scholarship_amount", "scholarship_paid_date")}
WIDE_SUFFIX = "__to"
WIDE_ALIASES = {"scholarship_paid_date": ("입금일자", "입금일")}


def _wide_aliases(column: Column, side: str) -> tuple[str, ...]:
    names = column.aliases + WIDE_ALIASES.get(column.key, ())
    return tuple(f"{side}{a}" for a in names) + tuple(f"{side}학기{a}" for a in names)


def _with_wide(spec: FormSpec) -> FormSpec:
    keys = WIDE_KEYS.get(spec.code, ())
    if not keys:
        return spec
    columns = [replace(c, aliases=c.aliases + _wide_aliases(c, "from")) if c.key in keys else c
               for c in spec.columns]
    for key in keys:
        base = spec.column(key)
        columns.append(Column(key + WIDE_SUFFIX, f"{base.header} (To 학기)", _wide_aliases(base, "to"),
                              base.parse, wide_of=key, in_template=False))
    return replace(spec, columns=tuple(columns))


SYNONYMS: dict[str, dict[str, list[str]]] = yaml.safe_load(
    (Path(__file__).parent / "synonyms.yaml").read_text(encoding="utf-8"))


def with_names(spec: FormSpec) -> FormSpec:
    """Every name that connects a column: the synonyms (WO-H9), and the header the blank form has with its note."""
    names = SYNONYMS.get(spec.code, {})
    if unknown := names.keys() - {c.key for c in spec.columns}:
        raise ValueError(f"synonyms.yaml: form {spec.code} has no column {', '.join(sorted(unknown))}")
    return replace(spec, columns=tuple(
        replace(c, aliases=(c.aliases or (c.header,)) + tuple(names.get(c.key, ())) + (
            (template_header(c),) if c.note else ())) for c in spec.columns))


def template_header(column: Column) -> str:
    """The column's name in the blank form: * when required, the condition when it is required only sometimes."""
    return column.header + (" *" if column.required else "") + (f" ({column.note})" if column.note else "")


FORMS = {code: with_names(_with_wide(spec)) for code, spec in FORMS.items()}

# Form (3) is read by the CMS's own upload (api/services/upload.py). It is here to look at a file's columns (WO-H9) and
# to tell a file of another form (WO-H10).
VISA_SPEC = FormSpec("3", "체류만료일·비자", (
    Column("student_no", "학번", FORMS["2"].column("student_no").aliases, required=True),
    Column("visa_type", "비자유형", ("비자유형", "비자", "visa")),
    Column("expiry_date", "체류만료일", ("체류만료일", "만료일", "expirydate", "expiry"), V.to_date, required=True),
    Column("issue_date", "발급일", ("발급일", "issuedate"), V.to_date),
))
