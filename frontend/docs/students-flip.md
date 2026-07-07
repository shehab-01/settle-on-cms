# 학생 명단 flip: table + risk modal live

The student roster table and its risk-score modal now read real data. Profile
drawer, home TOP5, and search stay on mock (their endpoints come later).

## Files

OVERWRITE:
- backend/api/routers/students.py — adds GET /students/{id}/risk (StudentRisk with
  reasons) alongside GET /students/list. (/list is declared before /{id}/risk, so
  no route-capture issue.)
- frontend/src/lib/api/students.ts — getStudentList → /students/list (LIVE),
  getStudentRisk → /students/{id}/risk (LIVE). getRiskTop5 / getStudentProfile /
  searchStudents unchanged (still mock). Removed now-unused mock imports.

No migration. Backend needs a RESTART (router change). Frontend hot-reloads.

## Apply + run

Backend (restart to pick up the new route):
```
docker compose ... restart backend
```
Frontend: overwrite the file; dev server reloads.

## Verify in the browser

학생관리 → 학생 명단:
- Table shows the REAL roster (your ~10 uploaded students, or 250 if you re-seed).
- 위험점수 column reflects real scores: 20260001 → 75점 (high, red pill),
  20260002 → 65 (mid), most others low (green).
- Click a score pill → risk modal shows the real contributing reasons
  (e.g. "불법체류 확정", "체류만료 N일 이내"). This is now LIVE.
- Click a name → profile drawer is still MOCK (empty for real students) until the
  profile slice.

## Make it look realistic (recommended)

The current DB has ~10 students. For a full roster + varied risk, re-seed:
```
docker compose ... exec backend python seeds/demo_gangseo.py         # 250 students
docker compose ... exec backend python seeds/demo_visa.py
docker compose ... exec backend python seeds/demo_dropout.py
docker compose ... exec backend python seeds/demo_law_education.py
docker compose ... exec backend python seeds/demo_tuition.py
docker compose ... exec backend python seeds/demo_language.py
docker compose ... exec backend python scripts/recalc_all.py
```
(attendance has no demo seed yet; upload sample_attendance.xlsx if you want
attendance-driven risk on the demo roster.)

## Next

- Risk modal is live; next student-detail slice = profile drawer
  (GET /students/{id} → 8 tabs) + home TOP5 (GET /students/risk/top5, trivial
  from the risk engine) + search.
- Then the indicator 명단 screens (dropout/tuition/law/language) — plain roster
  flips.
