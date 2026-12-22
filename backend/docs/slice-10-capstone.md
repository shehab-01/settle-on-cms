# Slice 10 — Capstone: certification summary + recalc-all + reset

Ties the 5 quantitative indicators into the IEQAS verdict, adds a one-call
recalc-everything, and a safe tenant-scoped data reset (answers "how do I clear
dummy data before testing real uploads?"). No schema change, no migration.

## Files (all NEW except main.py edit)

- `api/services/summary.py` — recalc_all, certification_summary, reset_tenant_data.
- `api/routers/indicators.py` — `GET /indicators/summary`.
- `api/routers/admin.py` — `POST /admin/recalc-all`, `POST /admin/reset?confirm=yes`.
- `scripts/recalc_all.py` — recalc all + print the certification summary.

## main.py (Claude Code edits)

    from api.routers.indicators import router as indicators_router
    from api.routers.admin import router as admin_router
    ...
    app.include_router(indicators_router)
    app.include_router(admin_router)

## Certification logic (CEO doc)

- MANDATORY (기본요건): illegal-stay must pass (within the certified threshold).
  CERTIFICATION_RISK / INVESTIGATION_RISK => mandatory fails => NOT certified,
  regardless of core.
- CORE (핵심지표): dropout, tuition, law-education, language — at least 3 of 4
  must pass. language passes iff NEW AND ENROLLED pass (grad-requirement policy
  AND is a future refinement; defaults to met).
- certified = mandatory_passed AND (core_passed_count >= 3).

## Endpoints

- `GET  /indicators/summary` — reads stored indicator_results, returns the verdict.
- `POST /admin/recalc-all` — re-runs all 5 indicators (each in its own savepoint),
  then returns the summary. Use after editing thresholds so results reflect the
  change without re-uploading.
- (Superseded in IEQAS v2.3 Phase 7: the reset now needs a school admin, the password again and the word
  초기화, backs up first and keeps audit logs — see docs/ieqas-decisions.md #109–111.)
- `POST /admin/reset?confirm=yes` — deletes uploaded + computed data for the
  tenant (students cascade to all domain tables; plus indicator_results,
  upload_batches, audit_logs). KEEPS the tenant baseline and the rulebook.
  Destructive; requires confirm=yes.

## Data-clearing workflow (your question)

To test the frontend Excel upload from a clean slate:
```
docker compose ... exec backend python -c "import urllib.request as u; print(u.urlopen(u.Request('http://localhost:3030/admin/reset?confirm=yes', b'', {})).read().decode())"
```
Then upload your real files; each commit recalcs; check `GET /indicators/summary`.
(A UI "Reset" button can call POST /admin/reset later, with the frontend work.)

## Run order

```
docker compose ... restart backend   # pick up the two new routers
docker compose ... exec backend python scripts/recalc_all.py
```

Expected summary: MANDATORY illegal_stay FAIL (CERTIFICATION_RISK); CORE 3/4
(dropout/tuition/law PASS, language FAIL); CERTIFIED: False.

## Verify endpoints (curl-style via python)

```
docker compose ... exec backend python -c "import urllib.request as u; print(u.urlopen('http://localhost:3030/indicators/summary').read().decode())"
docker compose ... exec backend python -c "import urllib.request as u; print(u.urlopen(u.Request('http://localhost:3030/admin/recalc-all', b'', {})).read().decode())"
```
