# Frontend integration — Step 2: wire the upload UI

The 엑셀 일괄 업로드 screen now really uploads to the backend: pick a type + file →
파일 검증 (preview) → 업로드 확정 (commit) → live history refresh. This is the path
the university team uses to load their data.

## Files

NEW:
- `frontend/src/lib/api/upload.ts` — validateUpload / commitUpload /
  getUploadHistory (real backend, no mock branch; multipart handled). Exports
  UPLOAD_SLUGS (index-ordered to match UPLOAD_TYPES).
- `frontend/src/components/upload/upload-history-table.tsx` — live history,
  refetches when `refreshKey` changes.
- `frontend/src/components/upload/upload-area.tsx` — client wrapper: template-
  download card + UploadPanel + history, sharing a refresh counter.

OVERWRITE:
- `frontend/src/components/upload/upload-panel.tsx` — stateful client component
  (type select → slug, drag/drop file, validate preview card, commit + recalc).
- the upload route's `page.tsx` — now just PageHeader + FlowSteps + <UploadArea/>.
  (Find the existing page that imports UploadPanel; overwrite THAT file. The zip
  ships it at src/app/upload/page.tsx as a placeholder — adjust to your route.)

## Type → slug mapping (UPLOAD_TYPES index → backend slug)

  0 student-info  1 topik  2 visa  3 attendance
  4 illegal-stay  5 tuition 6 law-education 7 dropout

## Multipart note

axiosInstance defaults to Content-Type application/json. The upload calls clear
that (set it to undefined) so the browser sets multipart/form-data WITH boundary.
No axiosInstance change needed.

## Preview / commit UX

- 파일 검증: shows 총 / 성공 / 오류 counts, 신규(insert) vs 수정(update), and the
  first 10 row errors (행 N · 필드 · 메시지) with "외 N건" overflow.
- 업로드 확정: shows success summary; if the response carries a recalc block, shows
  the recomputed indicator (e.g. "불법체류율 재계산 2.40% 미달 · CERTIFICATION_RISK",
  or language's NEW/ENROLLED sub-rates). History refreshes automatically.

## Prereqs to see it work

- Backend up on :3030; frontend `.env` has NEXT_PUBLIC_API_URL=http://localhost:3030
  (confirmed). CORS already allows :2020.
- USE_MOCK stays true globally — only the upload service calls the backend; other
  screens keep mocking until their own flip (Step 3).
- Frontend dev server hot-reloads; no rebuild.

## Test in the browser

1. Get a sample file onto your host (the fixtures live in the container):
   ```
   docker compose -f docker-compose.yml -f docker-compose.local.yml cp backend:/app/sample_student_info.xlsx ./
   docker compose -f docker-compose.yml -f docker-compose.local.yml cp backend:/app/sample_visa.xlsx ./
   ```
2. Open the 엑셀 일괄 업로드 screen (frontend on :2020).
3. Select "(1) 학생 기본정보 등록", drop sample_student_info.xlsx, 파일 검증 →
   expect 성공 10 / 오류 1 (bad email). 업로드 확정 → history gains a row.
4. Select "(3) 체류만료일·비자 등록", drop sample_visa.xlsx → 성공 7 / 오류 1
   (unknown student). Commit → recalc is null (visa has no indicator).
5. Try "(5) 불법체류 확인 등록" to see a recalc block appear after commit.

If a call fails with a network/CORS error, check the backend is on :3030 and the
browser console for the blocked origin.
