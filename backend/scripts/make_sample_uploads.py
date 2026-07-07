"""Write sample .xlsx upload fixtures — a coherent 10-student MIXED pass/fail
dataset for hand-verifying the calculation engine end to end.

All files share one roster (20260001..20260010) so 학번 match across templates.
Upload student-info FIRST (creates the roster); every other file references only
those 학번 (plus one intentional unknown-학번 error row per file to exercise
validation).

Baseline this dataset is designed for (set it in the 대학 기준 설정 / Settings
screen, or it won't reconcile):
    school_type = 4년제 (4YEAR) · 인증상태 = 인증유지대학 (CERTIFIED)
    소재지 = 수도권 (METRO) · 재적 외국인학생 수 = 10 · 신입 유학생 수 = 3
    국내학생 1인 평균 순등록금 = 4,000,000 · 평가연도 = 2026

Expected results after uploading all 8 (see backend/docs/calc-check.md):
    illegal-stay : 1명 → COUNT(≤1) PASS · 위험상태 NORMAL (조사 기준 비율구간은
                   재적 30명 이상부터라 10명 규모엔 비율 위험규칙이 없음)
    dropout      : 2/10 = 20%  → FAIL (certified <8%)
    law-education: 6/10 = 60%  → PASS (≥60%)
    tuition      : 3,280,000/4,000,000 = 82% → PASS (METRO ≥80%)
                   (한 명은 장학금 920,000 중 생활비지원 200,000 → 유효 장학금
                    720,000으로 동일 — 생활비 제외 규정 검증용)
    language     : NEW 2/3=66.7% PASS · ENROLLED 1/10=10% FAIL (분모=재적 10)
                   → language FAIL
    ⇒ mandatory PASS, core 2/4 → NOT CERTIFIED

Writes to /app (container CWD). Run inside the backend container:
  docker compose ... exec backend python scripts/make_sample_uploads.py
"""

from __future__ import annotations

import os

from openpyxl import Workbook

OUT_DIR = os.environ.get("SAMPLE_OUT_DIR", "/app")

# Roster of 10 (created by the student-info sample); others reference subsets.
ROSTER = [f"2026{i:04d}" for i in range(1, 11)]  # 20260001..20260010


def _write(name: str, headers: list[str], rows: list[list]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    path = os.path.join(OUT_DIR, name)
    wb.save(path)
    print(f"wrote {name} ({len(rows)} data rows)")


def main() -> None:
    # (1) student-info (00_Student_Master): creates the roster. Varied nationality/
    #     dept so the 국적별 page is interesting; one 휴학 for status variety; enriched
    #     with 영문명/국적코드(ISO)/학년/담당교수/담당자; +1 bad-email error row.
    ISO = {"베트남": "VNM", "중국": "CHN", "우즈베키스탄": "UZB", "몽골": "MNG"}
    # (student_no, name, nationality, department, status, admission, prof, staff, grade)
    base = [
        (ROSTER[0], "Nguyen H.", "베트남", "경영학과", "재학", "2026-03", "박서연 교수", "국제처 김담당", 1),
        (ROSTER[1], "Wang L.", "중국", "컴퓨터공학과", "재학", "2026-03", "이정훈 교수", "국제처 이담당", 1),
        (ROSTER[2], "Pham T.", "베트남", "호텔경영학과", "재학", "2025-03", "김도윤 교수", "국제처 박담당", 2),
        (ROSTER[3], "Chen Y.", "중국", "전자공학과", "재학", "2025-03", "최은서 교수", "국제처 최담당", 2),
        (ROSTER[4], "Karimov A.", "우즈베키스탄", "기계공학과", "재학", "2026-03", "정민재 교수", "국제처 이담당", 1),
        (ROSTER[5], "Bat E.", "몽골", "디자인학과", "휴학", "2025-09", "박서연 교수", "국제처 김담당", 2),
        (ROSTER[6], "Li W.", "중국", "경영학과", "재학", "2025-03", "이정훈 교수", "국제처 이담당", 2),
        (ROSTER[7], "Tran V.", "베트남", "컴퓨터공학과", "재학", "2026-03", "김도윤 교수", "국제처 박담당", 1),
        (ROSTER[8], "Zhao Q.", "중국", "무역학과", "재학", "2025-03", "최은서 교수", "국제처 최담당", 2),
        (ROSTER[9], "Rustam B.", "우즈베키스탄", "기계공학과", "재학", "2025-03", "정민재 교수", "국제처 이담당", 2),
    ]
    info = [
        [sno, name, name, nat, ISO.get(nat, ""), dept, grade, status, adm, "D-2",
         prof, staff, f"s{i+1}@ex.com"]
        for i, (sno, name, nat, dept, status, adm, prof, staff, grade) in enumerate(base)
    ]
    info.append(["20260099", "Bad Email", "Bad Email", "몽골", "MNG", "디자인학과", 1,
                 "재학", "2026-03", "D-2", "박서연 교수", "국제처 김담당", "not-an-email"])
    _write("sample_student_info.xlsx",
           ["student_no", "name", "name_en", "nationality", "국적코드", "department",
            "학년", "academic_status", "admission_ym", "visa_type", "담당교수", "담당자",
            "email"], info)

    # (2) 공인언어능력: NEW passes (2/3 — 분모는 신입 유학생 수 3), ENROLLED fails
    #     (1/10 — 분모는 재적 10). One NEW student proves via KIIP 5단계 (인정등급
    #     must carry the 단계 — the calc now gates alternatives by level).
    _write("sample_topik.xlsx",
           ["student_no", "구분", "인정유형", "TOPIK등급", "인정등급", "취득일"],
           [
               [ROSTER[0], "신입생", "TOPIK", "3급", "", "2026-01-10"],   # NEW TOPIK 3 ≥3 meets
               [ROSTER[1], "신입생", "TOPIK", "2급", "", "2026-01-10"],   # NEW TOPIK 2 <3 below
               [ROSTER[4], "신입생", "KIIP",  "",    "5단계", "2026-01-10"],  # NEW KIIP 5단계 meets -> NEW 2/3
               [ROSTER[2], "재학생", "TOPIK", "4급", "", "2026-01-10"],   # ENR TOPIK 4 ≥4 meets
               [ROSTER[3], "재학생", "TOPIK", "3급", "", "2026-01-10"],   # ENR TOPIK 3 <4 below
               [ROSTER[5], "재학생", "TOPIK", "TOPIK 3급", "", "2026-01-10"],  # ENR 3 <4 below -> ENR 1/3
           ])

    # (3) visa: mix of near + far expiry (drives 비자/불법체류 위험 screens);
    #     +1 unknown -> error.
    _write("sample_visa.xlsx",
           ["student_no", "비자유형", "체류만료일", "발급일"],
           [
               [ROSTER[0], "D-2", "2026-08-01", "2024-08-01"],
               [ROSTER[1], "D-2", "2026-08-20", "2024-08-20"],
               [ROSTER[2], "D-2", "2027-03-01", "2025-03-01"],
               [ROSTER[3], "D-2", "2026-09-15", "2024-09-15"],
               [ROSTER[4], "D-2", "2027-06-01", "2025-06-01"],
               [ROSTER[6], "D-2", "2026-07-25", "2024-07-25"],
               [ROSTER[7], "D-2", "2027-01-10", "2025-01-10"],
               ["29999999", "D-2", "2026-08-01", "2024-08-01"],  # unknown -> error
           ])

    # (4) attendance: 95,92,89,86,83,80,77,74,71,68 -> six are below 85% (ROSTER[4..9]),
    #     but the risk watchlist is ENROLLED-only, so the 휴학 student[5] drops off -> 5 rows.
    _write("sample_attendance.xlsx",
           ["student_no", "출석률", "학기"],
           [[sno, 95 - i * 3, "2026-1"] for i, sno in enumerate(ROSTER)])

    # (5) illegal-stay: 1 확정 -> COUNT(≤1) PASS. Only 확정 rows count; the 미확정
    #     row is recorded but excluded. Dates sit inside the 최근-1년 window for
    #     eval 2026 ('25-07-01 ~ '26-06-30). +1 unknown -> error.
    _write("sample_illegal_stay.xlsx",
           ["student_no", "불법체류확인일", "불법체류확정여부", "출입국기관통보여부", "사유", "출처"],
           [
               [ROSTER[0], "2026-06-12", "확정", "○", "체류기간 초과", "출입국 통보"],
               [ROSTER[1], "2026-06-20", "미확정", "-", "조사 진행중", "자체 확인"],
               ["29999999", "2026-06-25", "확정", "○", "체류기간 초과", "출입국 통보"],
           ])

    # (6) tuition: 5 등록 foreign students, each net 3,280,000 (paid 4,000,000 -
    #     schol 720,000). Avg 3,280,000 / domestic 4,000,000 = 82% -> PASS (METRO ≥80%).
    #     +1 미납 row (paid 0): excluded from the average per the official 산출표. If it
    #     were counted, avg would drop to 68% and the indicator would FAIL — so this
    #     row demonstrates that the 등록여부 exclusion is what keeps it passing.
    #     ROSTER[0] carries 장학금 920,000 of which 생활비지원 200,000 (기숙사비 대납):
    #     effective 장학금 = 720,000 → same net 3,280,000, proving the 생활비 carve-out.
    tuition_rows = [[ROSTER[0], "등록", "4,000,000", "920,000", "200,000", "2026-1"]]
    tuition_rows += [[sno, "등록", "4,000,000", "720,000", "0", "2026-1"] for sno in ROSTER[1:5]]
    tuition_rows.append([ROSTER[5], "미납", "0", "0", "0", "2026-1"])
    _write("sample_tuition.xlsx",
           ["student_no", "등록여부", "등록금납입액", "장학금수혜액", "생활비지원액", "학기"],
           tuition_rows)

    # (9) law-education 운영현황: 차수 1 covers the mandatory topics (필수 포함);
    #     차수 2 does not (비필수) -> completions tied to 차수 2 don't count.
    _write("sample_law_session.xlsx",
           ["차수", "교육일자", "교육시간", "교육주제", "필수주제포함여부", "강사기관"],
           [
               ["1", "2026-04-15", "2", "성폭력·성매매·가정폭력 예방 및 이민법", "포함", "법무부 인권강사"],
               ["2", "2026-05-20", "1", "일반 생활법률 안내", "미포함", "교내 행정팀"],
           ])

    # (7) law-education 이수자명단: 6 완료→차수1(필수), 1 완료→차수2(비필수 → 제외),
    #     1 미이수. 7 people completed but only 6 count -> 6/10 = 60% -> PASS (≥60%).
    #     The 차수-2 completion proves the 필수주제 exclusion is enforced.
    law_rows = []
    for i, sno in enumerate(ROSTER[:8]):
        if i < 6:
            law_rows.append([sno, "이수완료", "1", "2026-04-15", 1])
        elif i == 6:
            law_rows.append([sno, "이수완료", "2", "2026-05-20", 1])  # 비필수 차수 -> 제외
        else:
            law_rows.append([sno, "미이수", "", "", ""])
    _write("sample_law_education.xlsx",
           ["student_no", "이수여부", "차수", "이수일자", "교육시간"],
           law_rows)

    # (8) dropout: 2 students -> 2/10 = 20% -> FAIL (certified <8%). Dates sit
    #     inside the 편람 window for eval 2026 ('25-03-01 ~ '26-02-28).
    #     +1 unknown -> error.
    _write("sample_dropout.xlsx",
           ["student_no", "탈락일", "탈락유형", "탈락사유"],
           [
               [ROSTER[8], "2025-11-01", "자퇴", "학업 부적응"],
               [ROSTER[9], "2026-01-10", "제적", "미등록"],
               ["29999999", "2026-01-15", "자퇴", "본국 귀국"],
           ])


if __name__ == "__main__":
    main()
