"""Write sample .xlsx test fixtures for curl-testing the upload endpoints.

These are TEST FIXTURES (plain data), not the polished staff-facing templates.
Each file mixes valid rows with deliberately broken ones so you can see the
validate endpoint's error reporting.

Writes to /app (the container CWD) by default:
  sample_student_info.xlsx
  sample_illegal_stay.xlsx

Run inside the backend container:
  docker compose -f docker-compose.yml -f docker-compose.local.yml \
      exec backend python scripts/make_sample_uploads.py
"""

from __future__ import annotations

import os

from openpyxl import Workbook

OUT_DIR = os.environ.get("SAMPLE_OUT_DIR", "/app")


def _write(path: str, headers: list[str], rows: list[list]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    wb.save(path)
    print(f"wrote {path} ({len(rows)} data rows)")


def main() -> None:
    # --- student-info: 4 valid (2 new, 2 update existing), 1 broken email ---
    _write(
        os.path.join(OUT_DIR, "sample_student_info.xlsx"),
        ["student_no", "name", "nationality", "department", "academic_status",
         "admission_ym", "visa_type", "email"],
        [
            # NEW students (auto-created)
            ["20260001", "New Student A", "베트남", "경영학과", "재학", "2026-03", "D-2", "a@ex.com"],
            ["20260002", "New Student B", "중국", "컴퓨터공학과", "ENROLLED", "2026-03", "D-2", "b@ex.com"],
            # UPDATE existing (Pham T. was seeded) — changes department only
            ["20221045", "Pham T.", "베트남", "국제학과", "재학", "2022-03", "D-2", "pham@ex.com"],
            # UPDATE existing (Tran M. from demo_visa)
            ["20247000", "Tran M.", "베트남", "경영학과", "휴학", "2024-03", "D-2", "tran@ex.com"],
            # BROKEN: invalid email -> row reported as error, others still commit
            ["20260099", "Bad Email", "몽골", "디자인학과", "재학", "2026-03", "D-2", "not-an-email"],
        ],
    )

    # --- illegal-stay: 2 valid (existing students), 1 error (unknown 학번) ---
    _write(
        os.path.join(OUT_DIR, "sample_illegal_stay.xlsx"),
        ["student_no", "confirmed_date", "reason", "source"],
        [
            ["20221045", "2026-06-12", "체류기간 초과", "출입국 통보"],   # existing -> update
            ["20260001", "2026-07-01", "자격외 활동", "자체 확인"],       # will exist after student-info upload
            ["29999999", "2026-07-02", "체류기간 초과", "출입국 통보"],   # unknown student -> error row
        ],
    )


if __name__ == "__main__":
    main()
