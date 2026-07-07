# Frontend integration — Step 1: full 8-template upload coverage (backend)

Makes every one of the 8 UI templates accept an upload, so the upload screen is
honest before it's wired. Adds the two that were missing: visa (table existed)
and attendance (new table). No engine/recalc change; one migration.

## The 8 templates -> backend slugs (order matches frontend UPLOAD_TYPES)

  0 student-info   1 topik   2 visa   3 attendance
  4 illegal-stay   5 tuition 6 law-education 7 dropout

Built before: 0,1,4,5,6,7. Added now: 2 (visa), 3 (attendance).
visa/attendance do NOT trigger a recalc (visa feeds the roster/expiry screens;
attendance feeds future dropout early-warning). Both are error_if_missing
(student must already exist).

## Files

OVERWRITE: models/domain.py (+AttendanceRecord), models/__init__.py,
api/services/upload_schemas.py (+VISA +ATTENDANCE specs),
api/services/upload.py (+visa/attendance targets), api/routers/uploads.py
(+labels), scripts/make_sample_uploads.py (now writes all 8 fixtures).
NEW: alembic/versions/0009_attendance_records.py.

No new deps -> no rebuild. `alembic upgrade head` for attendance_records.

## Run order

```
docker compose ... exec backend alembic upgrade head
docker compose ... exec backend python scripts/make_sample_uploads.py   # 8 fixtures in /app
```

## Test all 8 via curl (post_upload.py helper from slice 05)

student-info FIRST (creates roster 20260001..20260010); then the rest reference it:
```
docker compose ... exec backend python scripts/post_upload.py student-info commit sample_student_info.xlsx
docker compose ... exec backend python scripts/post_upload.py topik        commit sample_topik.xlsx
docker compose ... exec backend python scripts/post_upload.py visa         commit sample_visa.xlsx
docker compose ... exec backend python scripts/post_upload.py attendance   commit sample_attendance.xlsx
docker compose ... exec backend python scripts/post_upload.py illegal-stay commit sample_illegal_stay.xlsx
docker compose ... exec backend python scripts/post_upload.py tuition      commit sample_tuition.xlsx
docker compose ... exec backend python scripts/post_upload.py law-education commit sample_law_education.xlsx
docker compose ... exec backend python scripts/post_upload.py dropout      commit sample_dropout.xlsx
docker compose ... exec backend python scripts/post_upload.py history
```
(tuition needs the domestic baseline set; run seeds/demo_tuition.py or set it, or
its recalc will report the baseline is missing — the upload still commits.)

Expected: each commit reports success/error counts; visa/attendance return
recalc=null; the indicator templates return a recalc block. The unknown-student
rows (29999999) show as errors, as designed.

## Drift check
```
docker compose ... exec backend alembic revision --autogenerate -m "drift_check_attendance"
```
Empty bodies -> delete; else paste (composite FK on attendance_records).

## Next (Step 2)

Frontend: create lib/api/upload.ts (validate/commit/history, multipart) + wire
UploadPanel (type select -> slug, file -> validate -> preview -> commit) + point
the history table at GET /uploads/history. Slug map: UPLOAD_TYPES index -> slug
per the table above.
