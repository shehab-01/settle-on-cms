# Slice 03 — Illegal-stay recalc (data → indicator_results)

Build-order step 3–4 (data side). First time real numbers flow to a stored
verdict. Backend-only; no endpoints yet (those + visa_records are slice 04).

## Files

- `models/domain.py` — Student, IllegalStayConfirmation.
- `models/__init__.py` — updated to register the domain models.
- `alembic/versions/0002_students_illegal_stay_confirmations.py` — the migration.
- `api/services/recalc.py` — `recalc_illegal_stay()`: numerator/denominator →
  engine → upsert indicator_results → audit row.
- `seeds/demo_gangseo.py` — Gangseo tenant + 5 confirmed-overstay students.
- `scripts/recalc_illegal_stay.py` — run recalc, print the stored verdict.

## Key decision: the denominator

`denominator = tenants.enrollment_count` (official Apr-1 baseline), NOT a count
of `students` rows. `students` is an operational subset (rosters, drawer, joins),
never the full census — counting it would understate enrollment badly. The same
number also drives threshold-bucket selection, so both stay consistent.

## Gangseo demo baseline

4YEAR / CERTIFIED / METRO / enrollment 250. 5 confirmed overstays →
5 / 250 = 2.00% vs certified 150–1000 threshold (< 2%) → FAIL → CERTIFICATION_RISK.
Numbers live at the top of `seeds/demo_gangseo.py`; edit + re-run to change.

## Run order (inside the backend container)

```
# 0. apply the new tables (you run migrations manually)
docker compose ... exec backend alembic upgrade head

# 1. thresholds (slice 02 — skip if already seeded)
docker compose ... exec backend python seeds/illegal_stay.py

# 2. Gangseo tenant + students + confirmations
docker compose ... exec backend python seeds/demo_gangseo.py

# 3. recalc + inspect
docker compose ... exec backend python scripts/recalc_illegal_stay.py
```

Expected recalc output: numerator 5, denominator 250, rate 2.00%, FAIL,
risk CERTIFICATION_RISK.

## Optional drift check (after upgrade)

```
docker compose ... exec backend alembic revision --autogenerate -m "drift_check3"
```
The generated file's upgrade()/downgrade() must be empty (`pass`); if so, delete
it and report no drift. If not, paste it.

## Next (slice 04)

`visa_records` + FastAPI routers for `/illegal-stay/risk` (confirmed reds +
near-expiry ambers) and `/students`, response-shaped to IllegalRiskRow /
StudentListRow, then flip `USE_MOCK=false`.
