"""The official NRF 2026 02 workbooks (degree programs) per track."""

from pathlib import Path

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def original_name(track_ko: str, year: int) -> str:
    """The name the 재단 gives the workbook."""
    return f"02. ({year}년_{track_ko}_학위과정) ㅇㅇ대학교.xlsx"


def template_path(track: str, year: int = 2026) -> Path:
    return TEMPLATES_DIR / f"{track}_{year}.xlsx"
