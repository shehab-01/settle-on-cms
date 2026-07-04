# Slice 08 — Tuition-burden indicator (등록금부담률)

Fourth quantitative indicator. Ratio of two averages, region-varying, and the
first to use the `region` threshold column.

## Engine change (re-verify illegal-stay!)

`evaluate_ratio_indicator` now takes `numerator` + `denominator` (+ optional
`bucket_count`) instead of a single `enrolled`. Count indicators pass the same
value for denominator and bucket_count (unchanged math); tuition passes
domestic-avg as denominator and enrollment as bucket_count. **Re-run
`scripts/verify_illegal_stay.py` after applying — must still be 1,278/1,278.**

## Formula & decisions

  ratio = avg_net_foreign / avg_net_domestic * 100     (net = paid - scholarship)

- Foreign avg is computed from tuition_records; domestic avg is the new tenant
  baseline `domestic_avg_net_tuition` (set once, per your choice).
- Direction normalized: all seeded rows are GTE (passed=True means "meets
  requirement"). CERTIFIED only. Region-varying:
  4YEAR/GRAD_SCHOOL METRO >= 80, NON_METRO >= 70; COLLEGE >= 70 (both regions).
- GRAD-school exclusion for general universities: a data-scoping refinement, not
  applied in MVP (foreign avg is over uploaded tuition rows).

## Files

OVERWRITE: api/services/rule_engine.py, api/services/recalc.py,
api/services/upload_schemas.py, api/services/upload.py, api/routers/uploads.py,
models/domain.py, models/__init__.py, models/foundation.py.
NEW: alembic/versions/0007_tuition.py, seeds/tuition.py, seeds/demo_tuition.py,
scripts/recalc_tuition.py, scripts/verify_tuition.py.

No new deps -> no rebuild. Migration ALTERs tenants (adds
domestic_avg_net_tuition) and creates tuition_records. New upload coercer `num`
(money; accepts thousands separators).

## Demo story

domestic 4,000,000; 30 foreign net 3,280,000 each -> 82.00% -> PASS (>= 80% metro).

## Run order (you, manually)

```
docker compose ... exec backend alembic upgrade head
docker compose ... exec backend python seeds/tuition.py            # thresholds
docker compose ... exec backend python scripts/verify_tuition.py   # boundary check
docker compose ... exec backend python seeds/demo_tuition.py       # baseline + 30 records
docker compose ... exec backend python scripts/recalc_tuition.py   # 82.00% PASS
docker compose ... exec backend python scripts/verify_illegal_stay.py  # engine safety net
```

## Upload path

slug `tuition`, columns: student_no (req), tuition_paid (req num),
scholarship (opt num, default 0), semester (opt). error_if_missing. Commit returns
a recalc block for TUITION_BURDEN.

## Drift check
```
docker compose ... exec backend alembic revision --autogenerate -m "drift_check8"
```
Empty bodies -> delete; else paste. (This migration ALTERs tenants — the added
column is the thing to confirm autogenerate sees as already-present.)
