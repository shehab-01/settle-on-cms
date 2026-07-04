# Slice 05 — Excel upload pipeline (student-info + illegal-stay)

The core intake loop from CEO doc §6, backend-only, curl-testable. Preview-then-
commit; nothing is written until commit. Two templates now; the machinery extends
to the other 6.

## Files

- `models/operations.py` — UploadBatch (upload history).
- `models/__init__.py` — registers UploadBatch (OVERWRITE).
- `alembic/versions/0004_upload_batches.py` — migration.
- `api/services/upload_schemas.py` — per-template column specs, header aliases
  (English + Korean), enum/date validators.
- `api/services/upload.py` — parse / analyze (validate + preview) / commit.
- `api/routers/uploads.py` — validate, commit, history endpoints.
- `api/schemas.py` — adds UploadHistory (OVERWRITE).
- `scripts/make_sample_uploads.py` — writes sample .xlsx fixtures for curl tests.

## New dependencies (requires an image REBUILD, not just restart)

Add to `backend/requirements.txt`:
    openpyxl==3.1.5
    python-multipart==0.0.9
`python-multipart` is required by FastAPI to accept file uploads; `openpyxl`
parses the workbooks.

## main.py (Claude Code edits)

    from api.routers.uploads import router as uploads_router
    ...
    app.include_router(uploads_router)

## Endpoints

- `POST /uploads/{template}/validate` (multipart `file`) — writes nothing.
  Returns `{template,total,valid,error,preview:{insert,update},errors:[{row,field,message}]}`.
- `POST /uploads/{template}/commit` (multipart `file`, optional `uploader`) —
  upserts valid rows by 학번 (per-row, only overwriting provided cells), writes an
  upload_batches row + audit entry, and runs recalc for the illegal-stay template.
  Returns the batch summary (with `recalc` block for illegal-stay).
- `GET /uploads/history` — `UploadHistory[]`.

`template` in {`student-info`, `illegal-stay`}.

## 학번 matching

- student-info: `auto_create` — unknown 학번 -> INSERT new student.
- illegal-stay: `error_if_missing` — unknown 학번 -> row reported as an error,
  other rows still commit. (Upload student-info first.)

Validation is strict-but-non-blocking: bad rows are reported and skipped; valid
rows still commit (matches the 성공/오류 counts the screen shows).

## Run order (you, manually)

```
# 0. add the two deps to requirements.txt, then REBUILD:
docker compose ... build backend
docker compose ... up -d backend
# 1. migrate
docker compose ... exec backend alembic upgrade head
# 2. write sample fixtures
docker compose ... exec backend python scripts/make_sample_uploads.py
```

## Test with curl (inside or from host; files live at /app in the container)

Run these from inside the container so the sample files are on hand:
```
docker compose ... exec backend sh -lc '
  curl -s -F "file=@/app/sample_student_info.xlsx" http://localhost:3030/uploads/student-info/validate;
  echo;
  curl -s -F "file=@/app/sample_student_info.xlsx" http://localhost:3030/uploads/student-info/commit;
  echo;
  curl -s -F "file=@/app/sample_illegal_stay.xlsx" http://localhost:3030/uploads/illegal-stay/validate;
  echo;
  curl -s -F "file=@/app/sample_illegal_stay.xlsx" http://localhost:3030/uploads/illegal-stay/commit;
  echo;
  curl -s http://localhost:3030/uploads/history;
'
```

Expected:
- student-info validate: total 5, valid 4, error 1 (bad email row), preview insert 2 / update 2.
- student-info commit: success 4명, error 1명; 20260001/20260002 created, Pham T. dept updated.
- illegal-stay validate: total 3, valid 2, error 1 (29999999 not found).
  (20260001 is valid only AFTER the student-info commit above.)
- illegal-stay commit: success 2명; recalc block present — numerator rises from 5
  to 6 (20260001 added), rate 6/250 = 2.40%, still CERTIFICATION_RISK.
- history: two rows, newest first, counts with 명 suffix.

## Deferred

Staff-facing styled .xlsx templates (download), and the UI USE_MOCK flip.

## Drift check (after upgrade)

```
docker compose ... exec backend alembic revision --autogenerate -m "drift_check5"
```
Empty bodies -> delete; else paste.
