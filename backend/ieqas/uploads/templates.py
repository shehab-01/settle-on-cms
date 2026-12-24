"""Downloadable blank upload forms: header row, one example row, dropdowns and a 작성요령 sheet.

Pure: builds the workbook from ``FORMS`` only.
"""

from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from ieqas.settings import UPLOAD_ROW_LIMIT
from ieqas.uploads.forms import FORMS, FormSpec, for_year
from ieqas.uploads.reader import UploadError


def spec_for(code: str) -> FormSpec:
    if code not in FORMS:
        raise UploadError(f"알 수 없는 양식입니다: {code}")
    return FORMS[code]


def template_workbook(code: str, row_limit: int = UPLOAD_ROW_LIMIT) -> bytes:
    """A blank form with the header row, one example row (column A = '예시'), dropdowns and a guide sheet."""
    return spec_workbook(spec_for(code), row_limit)


def spec_workbook(spec: FormSpec, row_limit: int = UPLOAD_ROW_LIMIT, year: int | None = None,
                  draft: bool = False) -> bytes:
    """``template_workbook`` for a given spec (the CMS adds its own columns to some forms). ``year``: written for that
    평가연도, which the title names (WO-Y5), with 초안 for a ``draft`` year (WO-Y8)."""
    if year is not None:
        spec = for_year(spec, year)
    wb = Workbook()
    ws = wb.active
    ws.title = f"양식{spec.code}"
    ws["A1"] = (f"양식 ({spec.code}) {spec.title}" + (f" · 평가연도 {year}" if year is not None else "")
                + (" · 초안(확인용)" if draft else ""))
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = spec.description
    header_fill = PatternFill("solid", fgColor="DDE7F3")
    columns = [c for c in spec.columns if c.in_template]
    for i, column in enumerate(columns, start=2):
        cell = ws.cell(row=3, column=i, value=column.header + (" *" if column.required else ""))
        cell.font, cell.fill = Font(bold=True), header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        if column.help:
            cell.comment = Comment(column.help, "SettleOn")
        if column.example is not None:
            ws.cell(row=4, column=i, value=column.example)
        letter = get_column_letter(i)
        ws.column_dimensions[letter].width = max(12, len(column.header) * 2 + 4)
        if column.choices:
            dv = DataValidation(type="list", formula1='"' + ",".join(column.choices) + '"', allow_blank=True)
            dv.add(f"{letter}5:{letter}{row_limit + 4}")
            ws.add_data_validation(dv)
    ws["A4"] = "예시"
    ws["A4"].font = Font(color="888888")
    ws.freeze_panes = "B4"
    guide = wb.create_sheet("작성요령")
    guide.append(["열", "필수", "설명", "선택값"])
    for column in columns:
        guide.append([column.header, "필수" if column.required else "", column.help, ", ".join(column.choices)])
    guide.column_dimensions["A"].width, guide.column_dimensions["C"].width = 18, 60
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
