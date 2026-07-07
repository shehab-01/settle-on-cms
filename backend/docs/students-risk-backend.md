# Students + deterministic risk scoring (backend foundation)

Phase 1-A per the CEO doc: Early-Warning OS, at-risk detection, DB-driven risk
classification levels. This is a deterministic (NOT AI) rollup of in-scope signals.

## Files

OVERWRITE: models/domain.py (+CounselingRecord), models/__init__.py.
NEW: models/risk.py (RiskRule), alembic/versions/0010_risk_and_counseling.py,
seeds/risk_rules.py, api/services/risk.py, api/routers/students.py.

## main.py (Claude Code edit)

    from api.routers.students import router as students_router
    ...
    app.include_router(students_router)

## Scoring (DB-driven, tunable in risk_rules)

signals: overstay +50, dropout +40, visa ≤30/60/90d +25/15/8, attendance
<70/<80% +20/10, TOPIK below required (LANGUAGE threshold) +15, law-ed not
completed +10. score capped 100. tone: high ≥70, mid ≥40, else low (matches the
frontend's StudentListRow.riskTone). reasons carry the doc's risk colors.
Conservative: no topik/law-ed record -> no penalty (unknown, not assumed).

## GET /students/list -> StudentListRow[]

id/name/nation/dept/prof/staff (real) · score+riskTone (computed live) ·
lastCounsel (from counseling_records, else "상담 이력 없음") · lastLogin "–"
(not tracked in 1-A). Risk is computed on read (batched: one query per signal
table), so it always reflects current data — no stored risk table to refresh.

## Run order

```
docker compose ... exec backend alembic upgrade head
docker compose ... exec backend python seeds/risk_rules.py       # 11 rules
docker compose ... exec backend python -c "import urllib.request as u; print(u.urlopen('http://localhost:3030/students/list').read().decode())"
```
With the current test DB (~10 students, some overstay/visa/attendance), expect a
few non-zero scores. Seed more or upload data for a fuller roster.

## Drift check
```
docker compose ... exec backend alembic revision --autogenerate -m "drift_check_risk"
```
Empty -> delete; else paste (two new tables + composite FK on counseling).

## Next (frontend flip — needs two files)

To wire the 학생 명단 screen I need:
- frontend/src/types/student.ts (StudentListRow etc.)
- frontend/src/components/student/students-table.tsx (it imports STUDENT_LIST as a
  const, so it needs a getStudentsList() getter + fetch)
Then: new lib/api/students.ts + StudentsTable rewrite. The profile drawer (8 tabs)
+ counseling-log CRUD are their own later slices.
