# 열 연결 확인·수정 (column mapping of the Excel upload)

How the columns of an uploaded file become the items of a form, and what the user sees when they do not match.
Work order: WO-M1, M2 (개정 7), WO-H8, H9, H10 (개정 8). Rewritten 2026-12-26.

Forms (1)(2)(4)–(9) are read by `api/services/ieqas_upload.py` on top of the pure package `ieqas/uploads`. Form (3) 비자 keeps
the older reader (`api/services/upload.py`, `upload_schemas.py`) and uses the same screen and checks. Form (10) has no mapping.

## How a column is connected

1. **Header row.** The first 20 rows are searched for the row that fits the form best; a header of two lines is joined with
   " › ". (`reader.locate_in`)
2. **By name.** A column is connected by itself only when its name *equals* the item's name in `ieqas/uploads/forms.py` or a
   name in the synonym list `ieqas/uploads/synonyms.yaml`. Case, spaces, `*` and line breaks do not matter. A name that only
   *contains* the item's name is not connected: it is recommended. (`reader.map_headers`)
3. **Saved connection.** If the school saved one for the same headers in the same order (`upload_mapping_profiles`, by header
   fingerprint), it is applied over the names. An item saved as "연결 안 함" stays without a column.

To teach the system a new name for every school, add it to `synonyms.yaml` and deploy.

## What is checked (`ieqas/uploads/connect.py`)

Every 검증 looks at each item once more, whoever connected it:

| state | when | said |
|---|---|---|
| `missing` | a required item has no column | 필수 항목인데 연결된 열이 없습니다 |
| `doubt` | most values of the column do not look like the item: 시험 이름, 급수, 숫자, 날짜, a choice | 연결이 맞는지 확인하세요. 이 열의 값(…)은 … 아닙니다 |
| `shared` | one column feeds two items | 연결이 맞는지 확인하세요. 같은 열이 … |
| `recommended` | an optional item has no column, but a free column's name begins with its name | 추천: … |
| `ok`, `none` | connected; or nothing to say | |

The first four are the N of **확인 필요 N**. A recommendation (`suggest`) comes from the values for 언어능력시험 and 등급, else from the
name. Nothing here changes a connection or stops an upload by itself; a missing required column does stop 확정, as before.

**The wrong form.** When another form suits the headers better, 검증 returns `other_form` and the screen offers 양식 바꾸기. It is not
said for a file with a saved connection.

## API

- `POST /uploads/{template}/validate` → `mapping`: `fingerprint`, `header_row`, `profile_applied`, `checks` (N), `columns`,
  `preview_rows`, and `fields` with `matched`, `state`, `message`, `suggest`. Also `other_form` and `first` (forms to upload before
  this one).
- `POST /uploads/{template}/mapping` `{fingerprint, mapping: {item: column index | null}}` saves the connection at once
  ("저장하고 적용"). The next 검증 of a file with these headers uses it.
- `validate`, `errors` and `commit` also take `mapping` for one request (used by tests and scripts, not by the screen).

## Screen (`components/upload`)

`upload-panel.tsx`: the summary cards and the **열 연결 확인·수정** button stay at the top while the rows scroll; the button turns
orange with 확인 필요 N. The editor opens by itself when a required column is missing, unless the file looks like another form's.
`mapping-editor.tsx`: 세틀온 항목 on the left → 파일 열 on the right, the file's first rows beside them, and under each item its
warning and recommendation.

## Tests

`tests/test_upload_connect.py`, `tests/test_upload_wide.py` (pure), `tests/test_rev8_db.py`, `tests/test_ieqas_upload_db.py` (database).
