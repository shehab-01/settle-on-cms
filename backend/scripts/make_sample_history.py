"""Write the files of 지난 연도 결과 입력 (종합 판정, WO-R8): the blank form indicator-history.xlsx with choice lists, and a
filled sample with illustrative values.

Run on the host (openpyxl installed): py scripts/make_sample_history.py
"""

from __future__ import annotations

import os

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

HEADERS = ["지표", "평가연도", "구분", "산출값", "통과여부", "신청트랙", "판정"]
WIDTHS = [18, 10, 9, 10, 10, 12, 15]
CHOICES = {
    "A": "등록금부담률,한국법령이수율,중도탈락률,공인언어능력,불법체류율",
    "C": "신입,재학",
    "E": "통과,미달",
    "F": "신규 인증,모니터링,실태조사",
    "G": "충족,미충족,정상,비자심사 강화",
}
# 평가연도 -> 신청트랙, 판정
YEARS = {2022: ("실태조사", "정상"), 2023: ("실태조사", "정상"), 2024: ("실태조사", "정상"), 2025: ("신규 인증", "충족")}

# (지표, 평가연도, 구분, 산출값, 통과여부) — past years only (2022–2025).
ROWS = [
    ("중도탈락률", 2022, "", 8.1, "미달"),
    ("중도탈락률", 2023, "", 7.4, "미달"),
    ("중도탈락률", 2024, "", 6.8, "통과"),
    ("중도탈락률", 2025, "", 6.0, "통과"),
    ("공인언어능력", 2022, "신입", 28, "미달"),
    ("공인언어능력", 2023, "신입", 31, "미달"),
    ("공인언어능력", 2024, "신입", 34, "통과"),
    ("공인언어능력", 2025, "신입", 36, "통과"),
    ("공인언어능력", 2022, "재학", 38, "미달"),
    ("공인언어능력", 2023, "재학", 40, "통과"),
    ("공인언어능력", 2024, "재학", 42, "통과"),
    ("공인언어능력", 2025, "재학", 44, "통과"),
    ("등록금부담률", 2022, "", 78, "미달"),
    ("등록금부담률", 2023, "", 80, "통과"),
    ("등록금부담률", 2024, "", 81, "통과"),
    ("등록금부담률", 2025, "", 82, "통과"),
    ("한국법령이수율", 2022, "", 55, "미달"),
    ("한국법령이수율", 2023, "", 58, "미달"),
    ("한국법령이수율", 2024, "", 60, "통과"),
    ("한국법령이수율", 2025, "", 62, "통과"),
    ("불법체류율", 2022, "", 2.5, "미달"),
    ("불법체류율", 2023, "", 2.1, "미달"),
    ("불법체류율", 2024, "", 1.8, "통과"),
    ("불법체류율", 2025, "", 1.5, "통과"),
]


def _out_dir() -> str:
    env = os.environ.get("TEMPLATES_OUT_DIR")
    if env:
        return env
    here = os.path.dirname(os.path.abspath(__file__))          # backend/scripts
    root = os.path.dirname(os.path.dirname(here))              # repo root
    return os.path.join(root, "frontend", "public", "templates")


def _write(path: str, rows: list[tuple]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "지난 연도 결과"
    ws.append(HEADERS)
    for cell, width in zip(ws[1], WIDTHS):
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="E8EEFC")
        ws.column_dimensions[cell.column_letter].width = width
    ws.freeze_panes = "A2"
    for column, choices in CHOICES.items():
        rule = DataValidation(type="list", formula1=f'"{choices}"', allow_blank=True)
        rule.add(f"{column}2:{column}200")
        ws.add_data_validation(rule)
    for r in rows:
        ws.append(list(r))
    wb.save(path)


def main() -> None:
    out = _out_dir()
    os.makedirs(out, exist_ok=True)
    _write(os.path.join(out, "indicator-history.xlsx"), [])
    _write(os.path.join(out, "sample-indicator-history.xlsx"), [(*r, *YEARS[r[1]]) for r in ROWS])
    print(f"wrote indicator-history.xlsx and sample-indicator-history.xlsx ({len(ROWS)} rows) -> {out}")


if __name__ == "__main__":
    main()
