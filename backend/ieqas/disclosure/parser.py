"""대학알리미 4-바-1 (언어능력) and 4-바-2 (중도탈락) file parser (WO-09).

The files open in LibreOffice but not always in openpyxl (customWidth error); ``read_tables`` converts them to CSV
when needed. Columns (0-based, WO §6):
    4-바-1 대학·전문대 (30 cols)       인원 7, 충족 19, TOPIK 20, 영어트랙 21, 영어권 22, 비율 23
    4-바-1 대학원·대학원대학 (46 cols)  인원 25, 충족 35, TOPIK 36, 영어트랙 37, 영어권 38, 비율 39
    4-바-2 대학·전문대 (21 cols)       재적(학위) 7, 탈락(학위) 14
    4-바-2 대학원·대학원대학 (25 cols)  재적 7~9 (석사·박사·통합), 탈락 16~18
A different column count or missing header words stops the import. Years: 4-바-1 base year = title year,
4-바-2 base year = title year − 1.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ieqas.uploads.reader import UploadError, read_tables

KIND_LANG, KIND_DROPOUT = "4-1", "4-2"
LEVEL_UNIV, LEVEL_COLLEGE, LEVEL_GRAD, LEVEL_GRAD_UNIV = "univ", "college", "grad", "grad_univ"
LEVEL_LABELS = {LEVEL_UNIV: "대학", LEVEL_COLLEGE: "전문대학", LEVEL_GRAD: "대학원", LEVEL_GRAD_UNIV: "대학원대학"}


@dataclass(frozen=True)
class Layout:
    kind: str
    grad_layout: bool
    columns: int
    fields: dict[str, tuple[int, ...]]  # field → column indices summed
    keywords: tuple[str, ...]


LAYOUTS = (
    Layout(KIND_LANG, False, 30, {"enrolled": (7,), "met": (19,), "topik": (20,), "english_track": (21,),
                                  "english_country": (22,), "rate": (23,)}, ("TOPIK",)),
    Layout(KIND_LANG, True, 46, {"enrolled": (25,), "met": (35,), "topik": (36,), "english_track": (37,),
                                 "english_country": (38,), "rate": (39,)}, ("TOPIK",)),
    Layout(KIND_DROPOUT, False, 21, {"enrolled": (7,), "dropped": (14,)}, ("탈락",)),
    Layout(KIND_DROPOUT, True, 25, {"enrolled": (7, 8, 9), "dropped": (16, 17, 18)}, ("탈락",)),
)
SUMMED_FIELDS = {"enrolled", "met", "topik", "english_track", "english_country", "dropped"}
_YEAR = re.compile(r"(20\d{2})\s*년")
_PAREN = re.compile(r"[(\[（［][^)\]）］]*(본교|본캠퍼스)[^)\]）］]*[)\]）］]")


def normalize_school_name(name: str | None) -> str:
    """'한국 대학교 (본교)' → '한국대학교'. Campus names stay (aliases live in school_name_maps)."""
    if not name:
        return ""
    s = _PAREN.sub("", str(name))
    s = re.sub(r"[_\-]?본교$", "", s.strip())
    return re.sub(r"\s+", "", s).replace("（", "(").replace("）", ")")


@dataclass
class ParsedDisclosure:
    kind: str
    school_level: str
    title_year: int
    base_year: int
    school_column: int
    rows: list[dict] = field(default_factory=list)  # every school row: {"school", "normalized", fields…}


def _width(table: list[list]) -> int:
    def used(row: list) -> int:
        return max((i + 1 for i, v in enumerate(row) if v not in (None, "")), default=0)

    widths = sorted((used(r) for r in table if any(v not in (None, "") for v in r)), reverse=True)
    return widths[0] if widths else 0


def _int(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, int | float) and not isinstance(value, bool):
        return int(value)
    s = str(value).replace(",", "").strip()
    if s in ("-", ""):
        return 0 if s == "-" else None
    try:
        return int(float(s))
    except ValueError:
        return None


def _level(text: str, layout: Layout, hint: str | None) -> str:
    if hint:
        if hint not in LEVEL_LABELS:
            raise UploadError(f"학교 구분 값이 아닙니다: {hint}")
        if (hint in (LEVEL_GRAD, LEVEL_GRAD_UNIV)) != layout.grad_layout:
            raise UploadError(f"{LEVEL_LABELS[hint]} 파일의 열 구성이 아닙니다 ({layout.columns}열)")
        return hint
    if layout.grad_layout:
        return LEVEL_GRAD_UNIV if "대학원대학" in text else LEVEL_GRAD
    return LEVEL_COLLEGE if "전문대" in text else LEVEL_UNIV


def parse_disclosure(content: bytes, file_name: str, *, school_level: str | None = None,
                     title_year: int | None = None) -> ParsedDisclosure:
    tables = read_tables(content, file_name)
    sheet, table = max(tables, key=lambda t: _width(t[1]))
    width = _width(table)
    candidates = [lay for lay in LAYOUTS if lay.columns == width]
    if not candidates:
        raise UploadError(f"대학알리미 4-바-1/4-바-2 파일의 열 수가 아닙니다 ({width}열; 30·46·21·25열만 읽습니다)")
    head_rows = table[:15]
    head_text = " ".join(str(v) for row in head_rows for v in row if v is not None)
    layout = next((lay for lay in candidates if all(k in head_text for k in lay.keywords)), None)
    if layout is None:
        raise UploadError(f"머리글이 예상과 다릅니다: {', '.join(candidates[0].keywords)} 열을 찾지 못했습니다")

    school_col = header_row = None
    for i, row in enumerate(head_rows):
        for j, v in enumerate(row):
            if v is not None and "학교명" in str(v).replace(" ", ""):
                school_col, header_row = j, i
                break
        if school_col is not None:
            break
    if school_col is None:
        raise UploadError("학교명 열을 찾지 못했습니다")

    if title_year is None:
        m = _YEAR.search(" ".join(str(v) for row in table[:header_row + 1] for v in row if v is not None))
        if m is None:
            raise UploadError("제목 연도를 찾지 못했습니다. 공시 연도를 입력해 주세요")
        title_year = int(m.group(1))
    base_year = title_year if layout.kind == KIND_LANG else title_year - 1

    rows = []
    key_col = layout.fields["enrolled"][0]
    for row in table[header_row + 1:]:  # 전문대 files have an empty row under the header: blank rows are skipped
        cells = list(row) + [None] * (layout.columns - len(row))
        school = cells[school_col]
        if school in (None, "") or _int(cells[key_col]) is None:
            continue
        values = {}
        for name, cols in layout.fields.items():
            nums = [_int(cells[c]) for c in cols]
            values[name] = sum(n or 0 for n in nums) if name in SUMMED_FIELDS else cells[cols[0]]
        rows.append({"school": str(school).strip(), "normalized": normalize_school_name(school), **values})
    if not rows:
        raise UploadError("학교 행을 찾지 못했습니다")
    return ParsedDisclosure(layout.kind, _level(head_text + " " + sheet, layout, school_level), title_year, base_year,
                            school_col, rows)
