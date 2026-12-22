"""Demo data for IEQAS v2.3: a fictional 4년제 university in Seoul with 100 degree students.

    python scripts/make_ieqas_demo.py OUT_DIR            # upload files + 안내 (no database needed)
    python scripts/make_ieqas_demo.py OUT_DIR --verify   # also load them into a throwaway school (rolled back),
                                                         # write the results into the 안내 and make the 서식 검증
                                                         # workbooks (needs DATABASE_URL and LibreOffice)

The files are filled into the CMS's own blank forms (엑셀 업로드 › 양식 내려받기), so the headers match. The story
(모니터링): before 소명 only 등록금 passes; after 소명 중도탈락 and 언어 pass too, so 3 of 4 core indicators pass and
the school keeps its certification (예상). 법령교육 stays under 60%. All names, numbers and contacts are made up.

Form (3) 체류만료일·비자 is not a v2.3 form (it feeds the 비자 관리 screens only); its expiry dates are counted from
the day the files are made, so the 만료 임박 buckets (30/60/90/180 days) are filled on the demo day. Remake the
files if the demo is weeks later.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import os
import random
import shutil
import sys
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DATABASE_URL", "postgresql://demo:demo@localhost:5432/demo")  # imports only; --verify needs a real one

from openpyxl import load_workbook  # noqa: E402

from api.services import ieqas_upload as up  # noqa: E402

RNG = random.Random(2026)

# ── the school ──────────────────────────────────────────────────────────────────────────────────────────────────────
SETTINGS = {
    "신청 트랙": "모니터링",
    "학교유형": "4년제 (대학)",
    "소재지 (시·도)": "서울특별시",
    "평가연도": "2026",
    "등록금 기준일 옵션": "선택1 · '25 2학기 10.1. / '26 1학기 4.1.",
    "법령교육 기준일 옵션": "선택1 · '25.4.1 재학 · '25.3.1~'26.2.28",
    "영어트랙 신입 성적 판정 (U-01)": "그대로 (신청서식 326점)",
    "재적 외국인학생 수 (4.1 기준)": "",  # set by build(): the roster's 재학·휴학 count
    "전체 유학생 수 (공시 4-바-2 총계)": "120",
    "신입 유학생 수 · 학위과정 / 대학원": "비워 둠 (명단에서 계산)",
}
VIDEO30_TEXT = "학칙 제45조의2: 국내 체류 외국인 유학생의 원격수업 이수학점은 학기 이수학점의 30% 이내로 한다."
ILLEGAL_OFFICIAL = 1
DOMESTIC_STUDENTS = 6200
DOMESTIC_TUITION_EACH = 4_600_000
TARGET_TUITION_RATIO = 0.86

# 학과 → (계열, 학기당 등록금 고지액). 호텔관광경영학과 has no 계열 in form (1): the 학과 → 계열 map fills it.
DEPTS = {
    "경영학과": ("인문사회계열", 4_200_000), "국제통상학과": ("인문사회계열", 4_200_000),
    "미디어커뮤니케이션학과": ("인문사회계열", 4_200_000), "한국어문화학과": ("인문사회계열", 3_900_000),
    "호텔관광경영학과": ("", 4_200_000), "컴퓨터공학과": ("공학계열", 4_800_000), "기계공학과": ("공학계열", 4_800_000),
    "실용음악과": ("예체능계열", 5_300_000), "디자인학과": ("예체능계열", 5_300_000),
}
ARTS = ("실용음악과", "디자인학과")
KOREAN = [d for d in DEPTS if d not in ARTS]
ENGLISH_TRACK_DEPTS = ("경영학과", "컴퓨터공학과")
GRAD_DEPTS = ("일반대학원 경영학과", "일반대학원 컴퓨터공학과", "일반대학원 한국어교육학과")

NAMES = {
    "베트남": (["응우옌", "쩐", "레", "팜", "호앙", "부", "당", "도"], ["반 안", "티 투", "꽝 민", "득 롱", "티 흐엉", "반 남", "투 짱", "민 쭝"]),
    "중국": (["왕", "리", "장", "류", "천", "양", "자오", "황"], ["웨이", "팡", "징", "레이", "쥔", "민", "하오", "링"]),
    "우즈베키스탄": (["카리모프", "유수포바", "라시도프", "토시마토바"], ["아지즈", "딜노자", "샤흐조드", "말리카"]),
    "몽골": (["간바타르", "체첵", "바야르", "오트공"], ["바트에르덴", "오윤", "테무진", "솔롱고"]),
    "네팔": (["샤르마", "구룽", "타파", "라이"], ["수닐", "아니타", "비시누", "프라샨트"]),
    "인도네시아": (["프라타마", "레스타리", "위자야", "사푸트라"], ["리즈키", "데위", "아디", "푸트리"]),
    "미국": (["존슨", "브라운", "밀러", "데이비스"], ["에밀리", "마이클", "올리비아", "제임스"]),
    "일본": (["사토", "다나카", "스즈키", "다카하시"], ["유키", "하루토", "아오이", "렌"]),
    "프랑스": (["마르탱", "베르나르", "뒤부아"], ["레아", "위고", "카미유"]),
    "카자흐스탄": (["누르라노바", "아바예프"], ["아이게림", "다니야르"]),
}
WESTERN = ("미국", "프랑스", "우즈베키스탄", "카자흐스탄")  # 이름 성 order


def name_for(nation: str) -> str:
    families, givens = NAMES[nation]
    f, g = RNG.choice(families), RNG.choice(givens)
    return f"{g} {f}" if nation in WESTERN else f"{f} {g}"


def term_label(term: str) -> str:
    y, s = term.split("-")
    return f"{y}년도 {s}학기"


def term_start(term: str) -> date:
    y, s = term.split("-")
    return date(int(y), 3, 2) if s == "1" else date(int(y), 9, 1)


@dataclass
class Student:
    no: str
    name: str
    nation: str
    dept: str
    level: str  # 학부 | 석사 | 박사
    kind: str  # 신입 | 편입
    track: str  # 1 | 2 | 3
    term: str  # 2025-2
    status: str = "재학"
    changed_on: date | None = None
    english_country: bool = False
    group: str = ""
    tags: set = field(default_factory=set)

    @property
    def field_group(self) -> str:
        return "대학원" if self.level != "학부" else DEPTS[self.dept][0]

    @property
    def is_new(self) -> bool:  # 2026 신입: admitted '25 2학기 or '26 1학기
        return self.kind == "신입" and self.term in ("2025-2", "2026-1")


STUDENTS: list[Student] = []
_serial = {}


def add(group: str, term: str, *, nation: str, dept: str, level: str = "학부", kind: str = "신입", track: str = "1",
        status: str = "재학", changed_on: date | None = None, english_country: bool = False, tags=()) -> Student:
    year = term.split("-")[0]
    _serial[year] = _serial.get(year, 0) + 1
    s = Student(f"{year}{_serial[year]:05d}", name_for(nation), nation, dept, level, kind, track, term, status,
                changed_on, english_country, group, set(tags))
    STUDENTS.append(s)
    return s


def build_students() -> None:
    nations = (["베트남"] * 31 + ["중국"] * 24 + ["우즈베키스탄"] * 12 + ["몽골"] * 8 + ["네팔"] * 7
               + ["인도네시아"] * 6 + ["일본"] * 4 + ["프랑스"] * 3 + ["카자흐스탄"] * 2)
    RNG.shuffle(nations)  # 97; the 3 미국 students are placed by hand (영어권)
    pick = iter(nations)
    terms = ["2022-1", "2022-2", "2023-1", "2023-2", "2024-1", "2024-2", "2025-1"]
    # 재학 학부, continuing (51): 5 영어트랙, 5 예체능, 2 영어권 (미국), 1 편입
    for i in range(51):
        term = terms[i % len(terms)]
        if i < 5:
            add("cont", term, nation=next(pick), dept=ENGLISH_TRACK_DEPTS[i % 2], track="3")
        elif i < 10:
            add("cont", term, nation=next(pick), dept=ARTS[i % 2], track="2")
        elif i < 12:
            add("cont", term, nation="미국", dept="국제통상학과", english_country=True)
        elif i == 12:
            add("cont", "2025-1", nation=next(pick), dept="경영학과", kind="편입")
        else:
            add("cont", term, nation=next(pick), dept=KOREAN[i % len(KOREAN)])
    # 학부 신입 (28): 12 in '25 2학기, 16 in '26 1학기; 4 영어트랙, 3 예체능, 1 영어권 (미국)
    for i in range(28):
        term = "2025-2" if i < 12 else "2026-1"
        if i in (0, 13, 14, 15):
            add("new", term, nation=next(pick), dept=ENGLISH_TRACK_DEPTS[i % 2], track="3")
        elif i in (1, 16, 17):
            add("new", term, nation=next(pick), dept=ARTS[i % 2], track="2")
        elif i == 18:
            add("new", term, nation="미국", dept="미디어커뮤니케이션학과", english_country=True)
        else:
            add("new", term, nation=next(pick), dept=KOREAN[i % len(KOREAN)])
    # 대학원 (10): 6 continuing (1 박사), 4 신입
    for i, term in enumerate(["2024-2", "2024-2", "2025-1", "2025-1", "2025-1"]):
        add("grad", term, nation=next(pick), dept=GRAD_DEPTS[i % 3], level="석사")
    add("grad_out", "2022-1", nation=next(pick), dept=GRAD_DEPTS[0], level="박사", status="수료",
        changed_on=date(2026, 2, 20))  # 박사 수료: not 재적 on '26.4.1, not a dropout
    for i, term in enumerate(["2025-2", "2025-2", "2026-1", "2026-1"]):
        add("grad_new", term, nation=next(pick), dept=GRAD_DEPTS[i % 3], level="석사")
    # 학적 변동 (11): 휴학 4, 자퇴 3, 제적 2, 졸업 2 (+ the 박사 수료 above)
    for term, on in (("2023-1", date(2025, 8, 25)), ("2024-1", date(2025, 8, 25)),
                     ("2023-2", date(2026, 2, 27)), ("2024-1", date(2026, 2, 27))):
        add("leave", term, nation=next(pick), dept=RNG.choice(KOREAN), status="휴학", changed_on=on)
    add("left", "2024-1", nation=next(pick), dept="경영학과", status="자퇴", changed_on=date(2025, 11, 14), tags={"transfer"})
    add("left", "2024-2", nation=next(pick), dept="컴퓨터공학과", status="자퇴", changed_on=date(2025, 6, 30))
    add("left", "2023-2", nation=next(pick), dept="호텔관광경영학과", status="제적", changed_on=date(2025, 12, 1),
        tags={"illegal"})
    add("left", "2024-1", nation=next(pick), dept="기계공학과", status="제적", changed_on=date(2026, 2, 13))
    for _ in range(2):
        add("grad_out", "2022-1", nation=next(pick), dept=RNG.choice(KOREAN), status="졸업", changed_on=date(2026, 2, 20))
    add("left", "2025-1", nation=next(pick), dept="한국어문화학과", status="자퇴", changed_on=date(2025, 8, 20),
        tags={"short_completion"})
    assert len(STUDENTS) == 100, len(STUDENTS)


# ── form contents ───────────────────────────────────────────────────────────────────────────────────────────────────
def form1() -> list[dict]:
    rows = []
    for i, s in enumerate(STUDENTS):
        year_level = 1 if s.is_new else min(4, 2026 - int(s.term[:4]) + (0 if s.term.endswith("2") else 1))
        rows.append({
            "학번": s.no, "성명": s.name, "국적": s.nation, "학과": s.dept, "계열": s.field_group,
            "과정구분": s.level, "입학구분": s.kind,
            "입학유형": {"1": "1.한국어트랙-비예체능계열", "2": "2.한국어트랙-예체능계열", "3": "3.영어트랙"}[s.track],
            "입학학기": term_label(s.term), "입학일": term_start(s.term), "학적상태": s.status,
            "학적변동일": s.changed_on, "영어권": "Y" if s.english_country else "N",
            "학년": year_level if s.level == "학부" else None, "비자유형": visa_type(s),
            "이메일": f"student{i + 1:03d}@hanguk-demo.ac.kr", "연락처": f"010-5100-{i + 1:04d}",
        })
    return rows


def form2() -> list[dict]:
    """신입: 15 of 32 meet before 소명, 4 more after. 재학: ~37% before, claims lift it over 40%."""
    rows: list[dict] = []

    def score(s, test, d, scope, claim=None, reason=None, sc=None):
        rows.append({"학번": s.no, "성명": s.name, "구분": scope, "언어능력시험": test, "점수": sc,
                     "성적취득일자": d, "소명코드": claim, "기타 소명사유": reason})

    new_ug = [s for s in STUDENTS if s.group == "new"]
    before_admission = lambda s: date(2025, 5, 18) if s.term == "2025-2" else date(2025, 11, 16)  # noqa: E731
    met_new = iter(["TOPIK 3급", "TOPIK 4급", "TOPIK 5급", "TOPIK 3급", "TOPIK 4급", "TOPIK 3급", "TOPIK 4급"])
    korean_new = [s for s in new_ug if s.track == "1" and not s.english_country]
    for i, s in enumerate(korean_new):
        if i < 7:
            score(s, next(met_new), before_admission(s), "신입")
        elif i < 9:  # TOPIK 2급 + 300시간 연수 (소명 ①)
            score(s, "TOPIK 2급", before_admission(s), "신입", claim="①")
        elif i == 9:  # 국내 고등학교 졸업 (소명 ⑥)
            score(s, None, None, "신입", claim="⑥")
        elif i < 13:
            score(s, "TOPIK 2급", before_admission(s), "신입")  # not met, no 소명
    for i, s in enumerate(s for s in new_ug if s.track == "2"):
        score(s, ["TOPIK 2급", "TOPIK 3급", "TOPIK 1급"][i], before_admission(s), "신입")  # 예체능: 2급 is enough
    for i, s in enumerate(s for s in new_ug if s.track == "3"):
        score(s, f"TOEFL IBT {[72, 85, 95, 80][i]}", date(2025, 6, 14), "신입", sc=[72, 85, 95, 80][i])
    for s in new_ug:
        if s.english_country:
            score(s, None, None, "신입", claim="⑨")  # 영어권 국가
    for i, s in enumerate(s for s in STUDENTS if s.group == "grad_new"):
        if i < 2:
            score(s, "TOPIK 4급", before_admission(s), "신입")
    # 재학 (basis '26.4.1)
    cont = [s for s in STUDENTS if s.group == "cont" and s.track == "1" and not s.english_country]
    for i, s in enumerate(cont):
        if i < 12:
            score(s, ["TOPIK 4급", "TOPIK 5급", "TOPIK 6급"][i % 3], date(2025, 7, 13), "재학")
        elif i < 15:  # 일정기준 충족 (소명 ①): TOPIK 3급 고득점 + 출석 90%+ + 평균 C 이상 (양식 4)
            score(s, "TOPIK 3급", date(2025, 10, 19), "재학", claim="①", sc=[142, 138, 146][i - 12])
            s.tags.add("claim1")
        elif i < 17:  # 사회통합프로그램 4단계 (소명 ③)
            score(s, None, None, "재학", claim="③")
        elif i == 17:  # 국내 학교 졸업 (소명 ⑤)
            score(s, None, None, "재학", claim="⑤")
        elif i < 30:
            score(s, "TOPIK 3급", date(2025, 4, 20), "재학")
    for i, s in enumerate(s for s in STUDENTS if s.group == "cont" and s.track == "2"):
        score(s, "TOPIK 3급" if i < 2 else "TOPIK 2급", date(2025, 7, 13), "재학")  # 예체능: 3급 is enough
    for i, s in enumerate(s for s in STUDENTS if s.group == "cont" and s.track == "3"):
        score(s, f"TOEFL IBT {[88, 76, 91, 69, 84][i]}", date(2024, 11, 9), "재학", sc=[88, 76, 91, 69, 84][i])
    # A score counts for both indicators (구분 only places a 소명). 신입생 제외 (재학 소명 ②): new students without
    # TOPIK 4급 leave the 재학 population after 소명.
    for s in korean_new[10:13]:
        score(s, None, None, "재학", claim="②")
    for s in [s for s in STUDENTS if s.group == "grad"][:3]:
        score(s, "TOPIK 4급", date(2025, 1, 19), "재학")
    return rows


def form4() -> list[dict]:
    rows = []
    for s in STUDENTS:
        if s.group not in ("cont", "grad"):
            continue
        if "claim1" in s.tags:
            rate, gpa = RNG.choice([93.5, 95.0, 96.2]), RNG.choice(["3.4", "3.1", "3.6"])
        else:
            rate, gpa = round(RNG.uniform(78, 99), 1), f"{RNG.uniform(2.0, 4.3):.1f}"
        rows.append({"학번": s.no, "성명": s.name, "출석률(%)": rate, "평균학점": gpa, "기준 학기": "2026년도 1학기"})
    return rows


def form5() -> list[dict]:
    return [{"학번": s.no, "성명": s.name, "확인일": date(2025, 11, 3), "담당자": "국제교류팀 김민지"}
            for s in STUDENTS if "illegal" in s.tags]


SCHOLARSHIPS = [("성적우수", 1_500_000), ("외국인전형", 1_260_000), ("성적우수", 2_100_000), ("저소득층", 800_000),
                ("외국인전형", 2_100_000), ("외국인전형", 1_680_000), ("교내", 1_000_000)]


def form6() -> list[dict]:
    """학부 only, one row per student per semester ('25 2학기, '26 1학기), with every exclusion the rules know."""
    rows = []
    for s in STUDENTS:
        if s.level != "학부":
            continue
        for sem in ("2025-2", "2026-1"):
            if term_start(s.term) > term_start(sem):
                continue  # not admitted yet
            if s.changed_on and s.changed_on < term_start(sem) and s.status != "재학":
                continue  # left before the semester
            if s.status == "졸업" and sem == "2026-1":
                continue
            billed = DEPTS[s.dept][1]
            paid = date(2025, 8, 22) if sem == "2025-2" else date(2026, 2, 20)
            sch_type, sch = (RNG.choice(SCHOLARSHIPS) if RNG.random() < 0.75 else (None, None))
            rows.append({"학번": s.no, "성명": s.name, "학기": term_label(sem), "등록금 고지액": billed, "납부일자": paid,
                         "납부방식": "완납", "환불여부": "N", "장학금 수혜액": sch, "장학금 구분": sch_type,
                         "장학금 입금일자": (date(2025, 9, 19) if sem == "2025-2" else date(2026, 3, 20)) if sch else None,
                         "장학금 지급확정": "Y" if sch else None, "결산서 반영": "Y" if sch else None, "복학일": None,
                         "비고": None})
    # The exceptions a reviewer will ask about (each shows its reason on the 명단 screen).
    by = {(r["학번"], r["학기"]): r for r in rows}
    cont = [s for s in STUDENTS if s.group == "cont" and s.level == "학부"]
    spring, fall = term_label("2026-1"), term_label("2025-2")
    by[(cont[20].no, spring)].update(환불여부="Y", 비고="1학기 중 일부 환불")
    by[(cont[21].no, spring)].update(환불여부="Y", 비고="등록 후 전액 환불")
    by[(cont[22].no, fall)].update(납부방식="분할", 납부일자=date(2025, 10, 15), 비고="분할납부, 기준일(10.1.) 이후 완납")
    by[(cont[23].no, spring)].update(**{"장학금 수혜액": 1_000_000, "장학금 구분": "교외", "장학금 입금일자": date(2026, 3, 20),
                                       "장학금 지급확정": "Y", "결산서 반영": "Y", "비고": "지자체 장학금 (교외)"})
    by[(cont[24].no, spring)].update(**{"장학금 수혜액": 600_000, "장학금 구분": "생활비성", "장학금 입금일자": date(2026, 3, 20),
                                       "장학금 지급확정": "Y", "결산서 반영": "Y", "비고": "기숙사비 지원"})
    by[(cont[25].no, spring)].update(**{"장학금 수혜액": 1_500_000, "장학금 구분": "성적우수", "장학금 입금일자": None,
                                       "장학금 지급확정": "N", "결산서 반영": "N", "비고": "지급 미확정"})
    by[(cont[26].no, fall)].update(**{"장학금 수혜액": 1_200_000, "장학금 구분": "성적우수", "장학금 입금일자": date(2025, 9, 19),
                                     "장학금 지급확정": "Y", "결산서 반영": "N", "비고": "결산서 미반영"})
    by[(cont[28].no, spring)].update(납부일자=date(2025, 2, 14), 복학일=date(2026, 2, 23),
                                     비고="휴학 전('25.2.) 납부, '26.2.23. 복학")
    by[(cont[27].no, spring)].update(**{"장학금 수혜액": 4_500_000, "장학금 구분": "성적우수", "장학금 입금일자": date(2026, 3, 20),
                                       "장학금 지급확정": "Y", "결산서 반영": "Y", "비고": "전액+생활 장학 (고지액 초과)"})
    return rows


def form9() -> list[dict]:
    base = {"주요내용": "출입국관리법·근로기준법·성희롱·성매매·가정폭력 관련 법령", "강사·기관": "서울출입국·외국인청 협력"}
    return [
        {"프로그램ID": "P1", "교육주제": "2025-1 한국법령 이해교육", "교육일자": date(2025, 5, 14), "교육시간": 60, "필수주제 포함": "Y", **base},
        {"프로그램ID": "P2", "교육주제": "2025-2 한국법령 이해교육", "교육일자": date(2025, 9, 10), "교육시간": 90, "필수주제 포함": "Y", **base},
        {"프로그램ID": "P3", "교육주제": "체류자격 설명회 (단축)", "교육일자": date(2025, 11, 20), "교육시간": 50, "필수주제 포함": "Y", **base},
        {"프로그램ID": "P4", "교육주제": "생활법률 특강", "교육일자": date(2026, 1, 15), "교육시간": 60, "필수주제 포함": "N",
         "주요내용": "임대차·근로계약", "강사·기관": "교내 법률상담소"},
        {"프로그램ID": "P5", "교육주제": "2026-1 신입생 법령교육", "교육일자": date(2026, 3, 18), "교육시간": 60, "필수주제 포함": "Y", **base},
    ]


def form7() -> list[dict]:
    """P1 + P2 count (34 students); P3 is too short, P4 lacks the required topics, P5 is after the window."""
    rows = []
    enrolled_0401 = [s for s in STUDENTS if s.group in ("cont", "grad", "leave", "left", "grad_out")
                     and term_start(s.term) <= date(2025, 4, 1)]
    order = sorted(enrolled_0401, key=lambda s: s.no)
    p1, p2 = order[:24], order[20:34]
    p3, p4 = order[34:40], order[40:45]
    for prog, group in (("P1", p1), ("P2", p2), ("P3", p3), ("P4", p4)):
        for s in group:
            rows.append({"학번": s.no, "성명": s.name, "프로그램ID": prog, "이수여부": "Y", "비고": None})
    for s in [s for s in STUDENTS if s.is_new][:8]:
        rows.append({"학번": s.no, "성명": s.name, "프로그램ID": "P5", "이수여부": "Y", "비고": "2026 신입생"})
    for s in order[45:47]:
        rows.append({"학번": s.no, "성명": s.name, "프로그램ID": "P2", "이수여부": "N", "비고": "중도 퇴실"})
    return rows


def form8() -> list[dict]:
    rows = []
    for s in STUDENTS:
        if "short_completion" in s.tags:
            rows.append({"학번": s.no, "성명": s.name, "연도/학기": "2025년도 1학기", "탈락일": s.changed_on,
                         "탈락사유": "1학기 수료 후 귀국", "소명내용": "1. 2학기 미만 수료자"})
        if "transfer" in s.tags:
            rows.append({"학번": s.no, "성명": s.name, "연도/학기": "2025년도 2학기", "탈락일": s.changed_on,
                         "탈락사유": "타 대학 편입", "소명내용": "2. 편입·재입학", "기타사유": "OO대학교 2026-1 편입 합격"})
        if "illegal" in s.tags:  # not counted: a student with an illegal-stay record can only be claimed as code 1
            rows.append({"학번": s.no, "성명": s.name, "연도/학기": "2025년도 2학기", "탈락일": s.changed_on,
                         "탈락사유": "장기 미등록 제적", "소명내용": "3. 기타", "기타사유": "가족 사정으로 귀국"})
    return rows


def visa_type(s: Student) -> str:
    return {"학부": "D-2-2", "석사": "D-2-3", "박사": "D-2-4"}[s.level]


TODAY = date.today()
VISA_TEMPLATE = Path(__file__).resolve().parents[2] / "frontend" / "public" / "templates" / "visa.xlsx"


def form3() -> list[dict]:
    """재적 students only. Days to expiry: 3 already past, 4 ≤30, 5 ≤60, 6 ≤90, 8 ≤180, the rest 7~24 months."""
    current = [s for s in STUDENTS if s.status in ("재학", "휴학")]
    spread = ([-RNG.randint(3, 40) for _ in range(3)] + [RNG.randint(3, 30) for _ in range(4)]
              + [RNG.randint(31, 60) for _ in range(5)] + [RNG.randint(61, 90) for _ in range(6)]
              + [RNG.randint(91, 180) for _ in range(8)])
    spread += [RNG.randint(200, 730) for _ in range(len(current) - len(spread))]
    RNG.shuffle(spread)
    rows = []
    for s, days in zip(current, spread):
        expiry = TODAY + timedelta(days=days)
        rows.append({"학번": s.no, "비자유형": visa_type(s), "체류만료일": expiry,
                     "발급일": expiry - timedelta(days=730 if s.level == "학부" else 365)})
    return rows


def write_visa(rows: list[dict], path: Path) -> None:
    if VISA_TEMPLATE.exists():  # the static template the upload page offers
        wb = load_workbook(VISA_TEMPLATE)
    else:
        from openpyxl import Workbook
        wb = Workbook()
        wb.active.append(["학번", "비자유형", "체류만료일", "발급일"])
    ws = wb.worksheets[0]
    headers = {str(c.value).strip(): c.column for c in ws[1] if c.value}
    for i, row in enumerate(rows, start=2):
        for key, value in row.items():
            cell = ws.cell(row=i, column=headers[key], value=value)
            if isinstance(value, date):
                cell.number_format = "yyyy-mm-dd"
    wb.save(path)


# (form code, upload slug, rows). This generation order is fixed so the random data stays the same.
GENERATE = (("1", "student-info", form1), ("9", "law-session", form9), ("7", "law-education", form7),
            ("6", "tuition", form6), ("2", "topik", form2), ("4", "attendance", form4),
            ("5", "illegal-stay", form5), ("8", "dropout", form8), ("3", "visa", form3))
# The upload page's order (frontend/src/lib/api/upload.ts UPLOAD_SLUGS): top to bottom works, (9) before (7).
UI_ORDER = ("1", "2", "3", "4", "5", "6", "9", "7", "8")
SLUGS = {code: slug for code, slug, _ in GENERATE}


def file_name(code: str) -> str:
    """Named like the upload page's row, e.g. '(6) 등록금·장학금 내역.xlsx'."""
    if code == "3":
        return "(3) 체류만료일·비자.xlsx"
    form = up.official_form(SLUGS[code])
    return f"({form.code}) {form.spec.title}.xlsx"

OPTIONAL_TUITION = "선택_등록금_보완입력시연용.xlsx"


def write_form(slug: str, rows: list[dict], path: Path) -> None:
    form = up.official_form(slug)
    wb = load_workbook(io.BytesIO(up.template_bytes(form)))
    ws = wb.worksheets[0]
    headers = {str(c.value).replace(" *", "").strip(): c.column for c in ws[3] if c.value}
    for i, row in enumerate(rows, start=5):  # row 4 is the template's 예시 row; the upload skips it
        for key, value in row.items():
            if key not in headers:
                raise KeyError(f"{path.name}: no column '{key}' in the form ({', '.join(headers)})")
            if value is not None:
                ws.cell(row=i, column=headers[key], value=value)
    wb.save(path)


def domestic_rows(foreign_net_per_head: float) -> list[dict]:
    """양식 (10) values so that the 등록금 부담률 (foreign net per head ÷ domestic net per head) lands near the target."""
    domestic_net = foreign_net_per_head / TARGET_TUITION_RATIO
    scholarship = DOMESTIC_STUDENTS * (DOMESTIC_TUITION_EACH - domestic_net)
    return [{"semester": term_label(sem), "student_count": DOMESTIC_STUDENTS,
             "tuition_total": DOMESTIC_STUDENTS * DOMESTIC_TUITION_EACH, "scholarship_total": int(round(scholarship, -6))}
            for sem in ("2025-2", "2026-1")]


def estimated_net(tuition: list[dict]) -> float:
    rs = [r for r in tuition if r["환불여부"] == "N"]
    return sum(r["등록금 고지액"] - (r["장학금 수혜액"] or 0) for r in rs) / len(rs)


MINIMAL_PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
               b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<<>>>>endobj\n"
               b"4 0 obj<</Length 44>>stream\nBT /F1 18 Tf 72 760 Td (Demo evidence) Tj ET\nendstream endobj\n"
               b"trailer<</Root 1 0 R>>\n%%EOF\n")


def enrolled_0401() -> int:
    return sum(1 for s in STUDENTS if s.status in ("재학", "휴학"))


def build(out: Path) -> dict:
    build_students()
    SETTINGS["재적 외국인학생 수 (4.1 기준)"] = str(enrolled_0401())
    out.mkdir(parents=True, exist_ok=True)
    made = {}
    for code, slug, rows_fn in GENERATE:
        made[code] = rows_fn()
        if code == "3":
            write_visa(made[code], out / file_name(code))
        else:
            write_form(slug, made[code], out / file_name(code))
    gaps = [dict(r) for r in made["6"]]  # 보완 입력 demo: two blanks the 등록금 indicator needs
    with_sch = [r for r in gaps if r["장학금 수혜액"] and r["장학금 지급확정"] == "Y"]
    with_sch[0]["장학금 지급확정"] = None
    gaps[3]["환불여부"] = None
    write_form("tuition", gaps, out / OPTIONAL_TUITION)
    (out / "증빙_예시.pdf").write_bytes(MINIMAL_PDF)
    made["10"] = domestic_rows(estimated_net(made["6"]))  # --verify replaces it with the counted values
    return made


# ── --verify: load into a throwaway school, report, make the 서식 검증 workbooks ────────────────────────────────────
async def list_counts(session, tenant_id) -> dict:
    """What the 명단·알림 screens show for the demo school (decision #126)."""
    from api.routers import dropout, illegal_stay, language, law_education, nationality, targets, tuition
    kw = {"session": session, "tenant_id": tenant_id}
    return {
        "targets": await targets.get_targets(**kw),
        "dropped": [(r.id, r.reason, r.claim) for r in await dropout.get_dropout_list(**kw)],
        "lang_rows": len(await language.get_language_list(**kw)),
        "law": len(await law_education.get_lawedu_list(**kw)),
        "overaid": [(r.id, r.semester, r.burden) for r in await tuition.get_tuition_list(below=30, **kw)],
        "nation": [(r.nation, r.count, r.illegal, r.dropout, r.lang) for r in await nationality.get_nation_analysis(**kw)],
        "report": [(r.id, r.status.label) for r in await illegal_stay.get_illegal_report(**kw)],
    }


async def verify(out: Path, made: dict) -> dict:
    from sqlalchemy.ext.asyncio import AsyncSession

    from api.services import ieqas_inputs, ieqas_supplement
    from api.services import ieqas_template_check as template_check
    from api.services.ieqas_recalc import compute
    from database import engine
    from ieqas.tools.libreoffice import recalculate
    from models import Tenant
    from seeds.rule_configs import seed as seed_rules

    report: dict = {"uploads": [], "tracks": {}}
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        await seed_rules(session, 2026)
        tenant = Tenant(slug=f"demo-{uuid.uuid4().hex[:8]}", name="한국대학교", school_type="4YEAR",
                        certification_status="CERTIFIED", region="METRO", enrollment_count=enrolled_0401(), track="monitoring",
                        sido="서울특별시", eval_year=2026, enrolled_foreign_count=enrolled_0401(), total_foreign_count=120,
                        illegal_stay_count_official=ILLEGAL_OFFICIAL, video30_rule_exists=True,
                        video30_rule_text=VIDEO30_TEXT)
        session.add(tenant)
        await session.flush()
        from api.services import upload as old_upload
        from api.services.upload_schemas import SPECS_BY_SLUG
        for code in UI_ORDER:  # exactly the page's order, top to bottom
            name = file_name(code)
            if code == "3":  # the old merge upload (not a v2.3 form)
                visa_spec = SPECS_BY_SLUG["visa"]
                va = await old_upload.analyze(visa_spec, (out / name).read_bytes(), session, tenant.id)
                if va.errors:
                    raise SystemExit(f"{name}: {len(va.errors)} error rows, e.g. {va.errors[:3]}")
                await old_upload.commit_records(visa_spec, va, session, tenant.id, uploader="demo")
                report["uploads"].append((name, {"insert": va.insert, "update": va.update, "delete": 0},
                                          {"정상": len(va.valid_records)}, []))
                continue
            a = await up.analyze(session, tenant, up.official_form(SLUGS[code]), (out / name).read_bytes(), name)
            errors = [(r.row_no, r.parsed.errors) for r in a.error_rows]
            results = {}
            for r in a.rows:
                results[r.result] = results.get(r.result, 0) + 1
            report["uploads"].append((name, a.preview, results, errors[:5]))
            if errors:
                raise SystemExit(f"{name}: {len(errors)} error rows, e.g. {errors[:3]}")
            await up.commit(session, tenant, a, uploader="demo")
        await ieqas_inputs.put_domestic(session, tenant, made["10"])
        await session.flush()
        cells = (await compute(session, tenant)).outcomes["tuition"].before.cells  # 천원
        made["10"] = domestic_rows((cells["c"] - cells["d"]) * 1000 / cells["b"])
        await ieqas_inputs.put_domestic(session, tenant, made["10"])
        await ieqas_inputs.put_dept_map(session, tenant, [{"department": "호텔관광경영학과", "field_group": "인문사회계열"}])
        await session.flush()
        # 공시값 as the school would type them. 4-바-2 (재적·중도탈락) is the dropout indicator's own input: it equals
        # the roster recount, and 소명 후 is left blank so the 양식 (8) list is used. 4-바-1 equals SettleOn's figures
        # except TOPIK 학위과정 (+1), to show the mismatch warning and its reason.
        first = (await compute(session, tenant)).outcomes
        recount = first["dropout"].before.detail["roster"]
        report["dropout_disclosure"] = {"enrolled": recount["enrolled"], "dropped": recount["dropped"]}
        lang = first["lang_enrolled"].before.cells
        report["lang_disclosure"] = {
            "enrolled_degree": lang.get("d1", 0), "enrolled_grad": lang.get("d2", 0),
            "topik_degree": lang.get("n1", 0) + 1, "topik_grad": lang.get("n2", 0),
            "english_track_degree": lang.get("n3", 0), "english_track_grad": lang.get("n4", 0),
            "english_country_degree": lang.get("n5", 0), "english_country_grad": lang.get("n6", 0)}
        await ieqas_inputs.put_disclosure(session, tenant, "dropout", {"title_year": 2026, "base_year": 2025,
                                                                        **report["dropout_disclosure"]})
        await ieqas_inputs.put_disclosure(session, tenant, "lang_enrolled", {"title_year": 2026, "base_year": 2026,
                                                                              **report["lang_disclosure"]})
        await session.flush()
        for track in ("monitoring", "new", "survey"):
            report["tracks"][track] = await compute(session, tenant, track)
        from api.services.home import home_summary
        report["home"] = (await home_summary(session, tenant_id=tenant.id, eval_year=2026))["todos"]
        report["lists"] = await list_counts(session, tenant.id)
        report["dropout_rows"] = [(r.student_no, r.code, r.counted, r.notes)
                                  for r in report["tracks"]["monitoring"].outcomes["dropout"].rows]
        cmp = await ieqas_inputs.compare(session, tenant)
        report["compare"] = {k: (v.get("status"), [i for i in v.get("items", []) if not i.get("match")])
                             for k, v in cmp.items() if isinstance(v, dict) and "status" in v}
        report["missing"] = await ieqas_supplement.missing(session, tenant)
        tc = await template_check.run(session, tenant, out / "_template_check")
        report["template_check"] = {t["track"]: t["counts"] for t in tc["tracks"]}
        mon = next(t for t in tc["tracks"] if t["track"] == "monitoring")
        match = out / "서식검증_02_모니터링_일치.xlsx"
        shutil.copy(mon["workbook"], match)
        # 불일치 copy: one 대학 검토 값 differs (법령교육 소명 전), recalculated so every formula keeps its value.
        from ieqas.tools.form_fill import cell_map
        sheet, cells = cell_map("monitoring", 2026)["law_edu"]
        wb = load_workbook(match)
        wb[sheet][cells["before.review"]] = 55.5
        edited = out / "_template_check" / "서식검증_02_모니터링_불일치.xlsx"
        wb.save(edited)
        recalc = recalculate([edited], out / "_template_check" / "re")[0]
        shutil.copy(recalc, out / "서식검증_02_모니터링_불일치.xlsx")
        report["mismatch_cell"] = f"{sheet}!{cells['before.review']}"
        from api.services.ieqas_form_check import check_workbook
        report["form_check"] = {}
        for name in ("서식검증_02_모니터링_일치.xlsx", "서식검증_02_모니터링_불일치.xlsx"):
            fc = await check_workbook(session, tenant, (out / name).read_bytes())
            report["form_check"][name] = (fc["counts"], [(r["label"], r["cell"], r["settleon"], r["school"])
                                                          for r in fc["rows"] if r["status"] != "match"], fc["warnings"])
        # 기준일 옵션 선택2 (a what-if the presenter can show by switching the option in 설정, then switching back)
        tenant.tuition_basis_option, tenant.law_basis_option = "option2", "option2"
        await session.flush()
        alt = (await compute(session, tenant)).outcomes
        report["option2"] = {"tuition": alt["tuition"].before, "law_edu": alt["law_edu"].before}
        tenant.tuition_basis_option, tenant.law_basis_option = "option1", "option1"
        await session.flush()
        # 보완 입력 demo file: 등록금 should be 확정 불가 with two items
        a = await up.analyze(session, tenant, up.official_form("tuition"), (out / OPTIONAL_TUITION).read_bytes(),
                             OPTIONAL_TUITION)
        await up.commit(session, tenant, a, uploader="demo")
        gap = (await compute(session, tenant)).outcomes["tuition"].before
        report["gaps_demo"] = (str(gap.status), gap.detail.get("missing", {}).get("count"),
                               [(f["label"], f["count"]) for f in gap.detail.get("missing", {}).get("fields", [])])
        await trans.rollback()
    await engine.dispose()
    shutil.rmtree(out / "_template_check", ignore_errors=True)
    return report


TRACK_KR = {"monitoring": "모니터링", "new": "신규", "survey": "실태조사"}
JUDGMENT_KR = {"met": "충족", "not_met": "미충족", "missing_input": "확정 불가", "excluded": "해당 없음"}
LANG_LABELS = {"enrolled": "유학생 수", "topik": "TOPIK", "english_track": "영어트랙", "english_country": "영어권"}


def pct(v) -> str:
    return "—" if v is None else f"{v:.2f}%"


def judged(v) -> str:
    key = str(v.judgment.value if hasattr(v.judgment, "value") else v.judgment) if v.judgment else str(v.status)
    return JUDGMENT_KR.get(key, key)


def basis(key: str, v) -> str:
    c = v.cells
    if key == "dropout":
        return f"탈락 {c['dropped']} ÷ 재적 {c['enrolled']}"
    if key == "tuition":
        return f"외국인 {c['b']}건, 고지 {c['c']:,} − 장학 {c['d']:,} (천원)"
    if key == "law_edu":
        return f"이수 {c.get('participants', '?')} ÷ 재학 {c.get('enrolled', '?')}"
    if key in ("lang_new", "lang_enrolled"):
        n = sum(c.get(f"n{i}", 0) for i in range(1, 9))
        return f"충족 {n} ÷ 대상 {c.get('d1', 0) + c.get('d2', 0)}"
    if key == "illegal_stay":
        return f"불법체류 {c.get('count', '?')}명 ÷ 재적 {c.get('enrolled', '?')}명"
    return ""


def guide(out: Path, made: dict, report: dict | None) -> None:
    lines = ["# 데모 데이터 안내 — 한국대학교 (가상 학교, 학위과정 100명)", "",
             "모든 이름·번호·연락처는 가상입니다. 먼저 설정 › 데이터 초기화를 마친 뒤, 아래 순서대로 진행하세요.", "",
             "## 1. 설정 › 대학 기준 설정", ""]
    lines += [f"- {k}: **{v}**" for k, v in SETTINGS.items()]
    lines += ["", "같은 화면의 **양식 (10) 내국인 학생 집계**:", "", "| 학기 | 내국인 학생 수 | 등록금 총액(원) | 장학금 총액(원) |",
              "|---|---|---|---|"]
    lines += [f"| {r['semester']} | {r['student_count']:,} | {r['tuition_total']:,} | {r['scholarship_total']:,} |"
              for r in made["10"]]
    lines += ["", "같은 화면의 **학과 → 계열 매핑**: 호텔관광경영학과 → **인문사회계열** "
              "(양식 1에서 이 학과의 계열을 일부러 비워 두어, 업로드 미리보기에 '계열 없음' 경고 10건이 보입니다)", "",
              "## 2. 데이터관리 › 엑셀 업로드 (화면의 양식 목록 순서 그대로, 위에서부터. 각각 미리보기 확인 후 반영)", "",
              "파일 이름이 화면의 양식 이름과 같습니다. (9) 운영현황이 (7) 이수보다 위에 있는 것은 의도된 순서입니다.", ""]
    lines += [f"{i}. `{file_name(code)}`" + (" (인증 지표와 무관, 비자 관리 화면용)" if code == "3" else "")
              for i, code in enumerate(UI_ORDER, start=1)]
    days = [(r["체류만료일"] - TODAY).days for r in made["3"]]
    lines += ["", f"비자 파일의 만료일은 파일을 만든 날({TODAY.isoformat()}) 기준입니다: 이미 만료 {sum(d < 0 for d in days)}명, "
              f"30일 이내 {sum(0 <= d <= 30 for d in days)}명, 31~60일 {sum(31 <= d <= 60 for d in days)}명, "
              f"61~90일 {sum(61 <= d <= 90 for d in days)}명, 91~180일 {sum(91 <= d <= 180 for d in days)}명, "
              f"그 이후 {sum(d > 180 for d in days)}명. 데모가 몇 주 뒤라면 파일을 다시 만드세요."]
    lines += ["", "## 3. 그 밖의 입력", "",
              f"- 인증관리 › 불법체류율: 공식 불법체류 인원 **{ILLEGAL_OFFICIAL}** (법무부 통보 값을 입력하는 칸)",
              f"- 인증관리 › 트랙별 종합 판정 › 단순동영상 30% 규정: **Y**, 규정 내용: {VIDEO30_TEXT}"]
    if report:
        d, l = report["dropout_disclosure"], report["lang_disclosure"]
        lines += ["- 인증관리 › 공시 대조 › 공시값 직접 입력 › **4-바-2 중도탈락**: 기준연도 **2025**, 공시 연도 **2026**, "
                  f"재적 **{d['enrolled']}**, 중도탈락 **{d['dropped']}**, 소명 후 재적·탈락은 **비워 둠** "
                  "(비워 두면 양식 8 소명자 명단으로 계산). 중도탈락률은 이 공시값으로 계산되므로 꼭 입력하세요.",
                  "- 같은 곳 **4-바-1 언어능력**: 기준연도 **2026**, 공시 연도 **2026**, "
                  + ", ".join(f"{LANG_LABELS[k.rsplit('_', 1)[0]]} · {'학위과정(대학원)' if k.endswith('grad') else '학위과정'} "
                              f"**{v}**" for k, v in l.items()),
                  f"  - TOPIK · 학위과정을 일부러 1 크게 넣었습니다 (SettleOn {l['topik_degree'] - 1}). "
                  "불일치 경고가 뜨면 사유 입력란에 예: '공시 입력 시 4.1. 이후 취득 성적 1건 포함'을 적어 시연하세요."]
    lines += ["- 소명 입력: 아무 소명에 `증빙_예시.pdf`를 첨부해 증빙 연결을 시연할 수 있습니다", "",
              "## 4. 선택 시연", "",
              f"- **보완 입력**: `{OPTIONAL_TUITION}`을 양식 (6)으로 다시 올리면 빈 칸 2개(환불여부, 장학금 지급확정) 때문에 "
              "등록금이 '확정 불가'가 됩니다. 데이터관리 › 보완 입력에서 환불여부 N, 지급확정 Y로 채우면 다시 판정됩니다. "
              f"끝나면 `{file_name('6')}`을 다시 올려 원래대로 돌려 두세요.",
              "- **서식 검증** (인증관리 › 서식 검증): `서식검증_02_모니터링_일치.xlsx`는 모든 칸 일치, "
              "`서식검증_02_모니터링_불일치.xlsx`는 "
              + (f"{report['mismatch_cell']} (법령교육 소명 전 대학 검토 값)을 50 → 55.5로 바꾼 파일이라 2곳이 다름으로 나옵니다 "
                 "(그 값, 그리고 옆 TRUE 확인 칸이 FALSE)." if report else "한 칸을 바꾼 파일입니다."),
              "- **서식 자동값 대조** (같은 화면): 3트랙 모두 일치로 나와야 합니다.", ""]
    if report:
        mon = report["tracks"]["monitoring"]
        lines += ["## 5. 예상 결과 (검증 실행 결과 그대로)", "", "### 모니터링 (이 학교의 트랙)", "",
                  "| 지표 | 소명 전 | 소명 후 | 근거 (소명 후) |", "|---|---|---|---|"]
        for key, label in (("dropout", "중도탈락률"), ("tuition", "등록금 부담률"), ("law_edu", "법령교육 이수율"),
                           ("lang_new", "언어능력 · 신입"), ("lang_enrolled", "언어능력 · 재학"), ("illegal_stay", "불법체류")):
            o = mon.outcomes.get(key)
            if o is None:
                continue
            lines.append(f"| {label} | {pct(o.before.ratio)} {judged(o.before)} | {pct(o.after.ratio)} {judged(o.after)} | "
                         f"{basis(key, o.after)} |")
        lines += ["", "| 트랙 | 예상 판정 |", "|---|---|"]
        lines += [f"| {TRACK_KR[t]} | {c.verdict.label} |" for t, c in report["tracks"].items()]
        lines += ["", "중도탈락 소명자 (양식 8): " + "; ".join(
            f"{no} 코드 {code} → {'반영' if ok else '미반영'}{' (' + ' / '.join(notes) + ')' if notes else ''}"
            for no, code, ok, notes in report["dropout_rows"])]
        lines += ["", "- 소명 전에는 핵심 4개 중 등록금만 충족 → 소명(중도탈락 C-1, 언어 재학 ①②③⑤ 등)으로 3개 충족이 되는 흐름입니다.",
                  "- 법령교육은 P3(50분, 최소 60분 미달), P4(필수주제 없음), P5(기간 이후)가 인정되지 않아 미충족으로 남습니다.",
                  f"- 홈 '오늘 해야 할 업무': 비자 만료 예정 {report['home']['visa']}명, 위험학생 {report['home']['risk']}명, "
                  f"법령교육 미이수 {report['home']['lawedu']}명, 언어능력 미충족 {report['home']['lang']}명 (소명 후, 학생당 1번)",
                  f"- 명단·알림 화면: {report['lists']}",
                  f"- 공시 대조: {report['compare']}",
                  f"- 서식 자동값 대조: {report['template_check']}",
                  f"- 보완 입력 시연 파일을 올리면: {report['gaps_demo']}",
                  "- 서식 검증: " + "; ".join(f"{name} → {counts} {diffs}" for name, (counts, diffs, _) in report["form_check"].items()),
                  f"- 설정에서 기준일 옵션을 **선택2**로 바꾸면: 등록금 {pct(report['option2']['tuition'].ratio)} "
                  f"({basis('tuition', report['option2']['tuition'])}), 법령교육 {pct(report['option2']['law_edu'].ratio)} "
                  f"({basis('law_edu', report['option2']['law_edu'])}). 시연 후 **선택1로 되돌리세요**.",
                  f"- 보완 입력 미입력 항목: {report['missing'].get('count', report['missing'])}", "",
                  "### 업로드 미리보기 (예상 건수)", ""]
        lines += [f"- {name}: 신규 {preview.get('insert')}건 · {', '.join(f'{k} {v}' for k, v in results.items())}"
                  for name, preview, results, _ in report["uploads"]]
        lines += ["", "등록금 '집계 제외'·'경고' 행은 일부러 넣은 예외입니다 (환불 2, 분할납부 미완료 1, 복학 전 납부 1, 교외·생활비성·"
                  "지급 미확정·결산서 미반영 장학금 각 1, 휴학·자퇴·제적 학기). 각 행에 사유가 표시됩니다."]
    lines += ["", "## 참고", "",
              "- 비자 관리: (3) 체류만료일·비자 파일을 올리면 만료 임박·연장 화면이 채워집니다. 연장 신청·예약은 화면에서 직접 입력합니다.",
              "- 홈의 '데모 모드 시나리오'는 홈 위젯만 내장 예시 숫자로 바꿔 보여 줍니다. 이 데이터를 보려면 '실데이터 (업로드 기반)'에 두세요."]
    (out / "데모_입력값_안내.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("out", type=Path)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    made = build(args.out)
    report = asyncio.run(verify(args.out, made)) if args.verify else None
    guide(args.out, made, report)
    print(f"wrote {len(list(args.out.iterdir()))} files to {args.out}")
    if report:
        print((args.out / "데모_입력값_안내.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
