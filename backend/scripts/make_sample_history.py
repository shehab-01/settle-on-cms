"""Write a FILLED sample 지표 이력 file (past-year indicator values) to import via
Settings → 지표 이력 가져오기. Bootstraps the dashboard 추이 charts with real
history; the current year (2026) then comes from recalc on the uploaded data.

Values are illustrative past years for the demo tenant. Run on the host (openpyxl
installed) — writes next to the blank templates so it's easy to grab:
  py scripts/make_sample_history.py
"""

from __future__ import annotations

import os

from openpyxl import Workbook

HEADERS = ["지표", "평가연도", "구분", "산출값", "통과여부"]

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


def main() -> None:
    out = _out_dir()
    os.makedirs(out, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.append(HEADERS)
    for r in ROWS:
        ws.append(list(r))
    path = os.path.join(out, "sample-indicator-history.xlsx")
    wb.save(path)
    print(f"wrote sample-indicator-history.xlsx ({len(ROWS)} rows) -> {out}")


if __name__ == "__main__":
    main()
