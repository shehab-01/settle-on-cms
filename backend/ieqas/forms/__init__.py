"""The official NRF 2026 02 workbooks (degree programs) per track."""

from pathlib import Path

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def template_path(track: str, year: int = 2026) -> Path:
    return TEMPLATES_DIR / f"{track}_{year}.xlsx"
