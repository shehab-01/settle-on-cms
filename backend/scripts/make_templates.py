"""Write the downloadable BLANK upload templates (header-only .xlsx).

These are the staff-facing templates offered on the 엑셀 업로드 screen. Their
headers match the upload specs in api/services/upload_schemas.py (official IEQAS
v3 columns), so a file filled under these headers validates cleanly.

Header-only by design (no example rows) so nothing accidental gets uploaded.

Writes to TEMPLATES_OUT_DIR (default: the repo's frontend/public/templates).
In the backend container that path doesn't exist, so set it to /app and copy out:
  docker compose ... exec -e TEMPLATES_OUT_DIR=/app/_templates backend \
      python scripts/make_templates.py
then copy /app/_templates/*.xlsx into frontend/public/templates/.
"""

from __future__ import annotations

import os

from openpyxl import Workbook
from openpyxl.styles import Alignment

# filename (slug) -> header row.
# Headers mirror the CEO's official IEQAS v3 workbook sheets column-for-column
# (multi-line header cells included) so staff can paste straight from that
# workbook. Deviations, per sheet:
#   - "(자동)" VLOOKUP echo columns are dropped where they carry no input
#     (law-education/dropout/topik); kept on illegal-stay/tuition where the v3
#     sheet lists them as plain columns.
#   - calc-critical columns the v3 sheets lack are appended: tuition
#     생활비지원액(원) (편람 생활비지원 carve-out), topik TOPIK등급, student-info
#     학위과정/전공.
#   - formula summary columns (이수율(%), 충족여부(자동) …) are dropped; the
#     backend computes them.
TEMPLATES: dict[str, list[str]] = {
    "student-info": [
        "student_id\n(학번)", "성명", "성명(영문)", "국적", "국적코드(ISO)", "학과",
        "학년", "비자유형", "체류만료일", "재학상태", "입학연도", "담당교수", "담당자",
        "연락처", "이메일", "비고", "학위과정", "전공",
    ],
    "topik": [
        "No", "student_id\n(학번)", "구분\n(신입/재학)",
        "competency_type\n(TOPIK/KIIP/LANG_PROG)", "TOPIK등급", "인정등급/\n이수단계",
        "취득일", "증빙자료", "비고",
    ],
    "visa": ["학번", "비자유형", "체류만료일", "발급일"],
    "attendance": ["학번", "출석률", "학기"],
    "illegal-stay": [
        "No", "student_id\n(학번)", "성명", "국적", "비자유형", "재적기준일\n(4.1)",
        "체류만료일", "불법체류\n확인일", "불법체류\n확정여부", "출입국기관\n통보여부",
        "증빙자료명", "비고·소명",
    ],
    "tuition": [
        "No", "student_id\n(학번)", "성명", "국적", "학과", "등록여부", "학기",
        "등록금 납입액(원)", "장학금 수혜액(원)", "생활비지원액(원)", "실납입액(원)",
        "증빙자료명", "비고·소명",
    ],
    "law-education": [
        "No", "student_id\n(학번)", "회차\n(03시트)", "이수일자", "이수여부",
        "출석 서명", "증빙자료명", "비고",
    ],
    "dropout": [
        "No", "student_id\n(학번)", "탈락일자", "탈락 사유", "소명 내용", "담당교수",
        "증빙자료명", "비고",
    ],
    "law-session": [
        "회차", "교육일자", "교육시간(h)", "교육 주제", "필수주제\n포함여부",
        "강사/기관", "대상 학생 수", "이수자 수", "증빙자료명", "비고·소명",
    ],
    "indicator-history": ["지표", "평가연도", "구분", "산출값", "통과여부"],
}


def _out_dir() -> str:
    env = os.environ.get("TEMPLATES_OUT_DIR")
    if env:
        return env
    here = os.path.dirname(os.path.abspath(__file__))          # backend/scripts
    root = os.path.dirname(os.path.dirname(here))              # repo root
    return os.path.join(root, "frontend", "public", "templates")


def main() -> None:
    out = _out_dir()
    os.makedirs(out, exist_ok=True)
    for slug, headers in TEMPLATES.items():
        wb = Workbook()
        ws = wb.active
        ws.title = slug
        ws.append(headers)
        for cell in ws[1]:
            if isinstance(cell.value, str) and "\n" in cell.value:
                cell.alignment = Alignment(wrap_text=True)
        path = os.path.join(out, f"{slug}.xlsx")
        wb.save(path)
        print(f"wrote {slug}.xlsx ({len(headers)} cols)")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
