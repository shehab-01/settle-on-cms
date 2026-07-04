# Slice 06 — Dropout indicator (중도탈락률)

Replicates the illegal-stay vertical for dropout, and generalizes the engine so
future indicators don't copy judgment logic.

## Engine generalization (important)

`rule_engine.py` now exposes `evaluate_ratio_indicator(code=..., ...)` used by all
quantitative indicators. `evaluate_illegal_stay` is a thin wrapper that adds the
3-level risk classification. This is an internal refactor — illegal-stay verdicts
are unchanged. **Re-run `scripts/verify_illegal_stay.py` after applying; it must
still print 1,278/1,278 ALL CASES MATCH.**

## Files (many OVERWRITE due to the refactor)

- `api/services/rule_engine.py` — generalized (OVERWRITE)
- `api/services/recalc.py` — shared upsert + recalc_dropout (OVERWRITE)
- `api/services/upload_schemas.py` — adds DROPOUT template (OVERWRITE)
- `api/services/upload.py` — recalc dispatch by template (OVERWRITE)
- `api/routers/uploads.py` — DROPOUT history label (OVERWRITE)
- `models/domain.py` — adds DropoutRecord (OVERWRITE)
- `models/__init__.py` — registers DropoutRecord (OVERWRITE)
- `alembic/versions/0005_dropout_records.py` — migration (new)
- `seeds/dropout.py` — indicator + 12 thresholds (new)
- `seeds/demo_dropout.py` — 16 dropped-out students (new)
- `scripts/recalc_dropout.py` — recalc + inspect (new)
- `scripts/verify_dropout.py` — threshold boundary check (new)

No new dependencies -> no rebuild (files picked up live via the volume mount);
`alembic upgrade head` for the new table.

## Rulebook (CEO doc, CERTIFIED only, all RATIO/LT)

  4YEAR / GRAD_SCHOOL:  <100 <8% | 100-500 <7% | 500-1000 <6.5% | >=1000 <6%
  COLLEGE (+1%p):       <100 <9% | 100-500 <8% | 500-1000 <7.5% | >=1000 <7%

No risk-status levels — plain pass/fail (`risk_status` stays null). Window
(Mar 1 prior yr – Feb 28) not applied yet; counts all dropout_records for the
tenant (single eval cycle), same simplification as illegal-stay.

## Run order (you, manually)

```
docker compose ... exec backend alembic upgrade head
docker compose ... exec backend python seeds/dropout.py           # thresholds
docker compose ... exec backend python scripts/verify_dropout.py  # boundary check
docker compose ... exec backend python seeds/demo_dropout.py      # 16 dropouts
docker compose ... exec backend python scripts/recalc_dropout.py  # 6.40% PASS
docker compose ... exec backend python scripts/verify_illegal_stay.py  # refactor safety net
```

## Test the upload path (dropout template)

Add a sample dropout workbook by extending scripts/make_sample_uploads.py, or
reuse the pattern; then:
```
docker compose ... exec backend python scripts/post_upload.py dropout validate <file>.xlsx
docker compose ... exec backend python scripts/post_upload.py dropout commit   <file>.xlsx
```
Commit returns a recalc block for DROPOUT_RATE.

## Drift check
```
docker compose ... exec backend alembic revision --autogenerate -m "drift_check6"
```
Empty bodies -> delete; else paste.
