# Frontend integration — Step 4: download templates (static, in public/)

Closes the data-collection loop: staff can download a blank template, fill it,
and upload it. Templates are static files in public/ (Next.js serves them
directly — no backend, no CORS).

## Files

NEW (8 templates → served at /templates/<slug>.xlsx):
  frontend/public/templates/student-info.xlsx
  frontend/public/templates/topik.xlsx
  frontend/public/templates/visa.xlsx
  frontend/public/templates/attendance.xlsx
  frontend/public/templates/illegal-stay.xlsx
  frontend/public/templates/tuition.xlsx
  frontend/public/templates/law-education.xlsx
  frontend/public/templates/dropout.xlsx

OVERWRITE:
  frontend/src/components/upload/upload-area.tsx — the "다운로드" buttons are now
  <a href="/templates/<slug>.xlsx" download="<한글>_양식.xlsx"> (index-mapped to
  UPLOAD_TEMPLATES order).

## Each template

- Headers use the exact canonical Korean names the upload parser recognizes, so a
  downloaded → filled → uploaded file validates without header tweaks. (An extra
  이름 column is included for human readability; the parser ignores it for all
  templates except 학생 기본정보, where 이름 = name.)
- Bold blue frozen header row, sized columns, and 1-2 example rows to replace.

## Apply

Place the 8 files under frontend/public/templates/ and overwrite upload-area.tsx.
No backend change; dev server serves the files immediately.

## Verify

On 엑셀 일괄 업로드, click any 다운로드 button → the .xlsx downloads. Open it, keep the
header row, replace the example rows with real data, then upload it back via the
panel — it should validate cleanly (학번 must reference existing students for all
templates except 학생 기본정보, which creates them).

## Round-trip test

1. Download 학생기본정보_양식.xlsx, keep headers, put a couple real 학번s, upload via
   "(1) 학생 기본정보 등록" → creates them.
2. Download 불법체류확인_양식.xlsx, reference one of those 학번s, upload via
   "(5) 불법체류 확인 등록" → commits + shows the 불법체류율 recalc.
