# Slice 09 — Language indicator (공인언어능력) — FINAL quantitative indicator

Fifth and last quantitative indicator. One code `LANGUAGE` with NEW/ENROLLED
sub-rate rows (confirmed against the frontend, which has no separate language
indicator structure — new/enrolled is a per-row applicant_type).

## No rule_engine change

`recalc_language` reuses exported `resolve_threshold` + `compare` + `ratio_pct`
(it needs the resolved row's required_grade to build the numerator). So no engine
overwrite and no illegal-stay re-verify needed.

## Model

- Two result rows per tenant/year: (LANGUAGE, NEW) and (LANGUAGE, ENROLLED),
  stored via the applicant_type column (uq_indicator_results is NULLS NOT
  DISTINCT, so NEW/ENROLLED and the NULL rows coexist).
- Overall LANGUAGE pass = NEW.passed AND ENROLLED.passed (AND grad-requirement
  policy — deferred to the summary endpoint).

## Rulebook (CERTIFIED)

  NEW:      4YEAR/GRAD_SCHOOL required TOPIK_3, COLLEGE TOPIK_2
            rate bar 2025 >= 30, 2026+ >= 40  (two effective_year rows each)
  ENROLLED: 4YEAR/GRAD_SCHOOL required TOPIK_4, COLLEGE TOPIK_3
            rate bar >= 40 (one row, 2025 covers 2026)
  -> 9 threshold rows. required_grade drives the numerator (level >= required);
  threshold_value/comparator (GTE) drive the pass bar.

Per-sub-rate denominator = count of TOPIK records of that applicant_type;
numerator = those meeting the required grade. (Upload-population caveat; a
per-tenant new/enrolled baseline could replace it later.)

## Files

OVERWRITE: api/services/recalc.py, api/services/upload_schemas.py,
api/services/upload.py, api/routers/uploads.py, models/domain.py,
models/__init__.py.
NEW: alembic/versions/0008_topik_scores.py, seeds/language.py,
seeds/demo_language.py, scripts/recalc_language.py, scripts/verify_language.py.

No new deps -> no rebuild. New coercers: `topik` (level 1-6 from '3급' etc.) and
`enum:APPTYPE` (신입생/재학생 -> NEW/ENROLLED).

## Demo story

NEW 18/50 = 36% FAIL + ENROLLED 22/50 = 44% PASS -> LANGUAGE overall FAIL.

## Run order (you, manually)

```
docker compose ... exec backend alembic upgrade head
docker compose ... exec backend python seeds/language.py            # 9 thresholds
docker compose ... exec backend python scripts/verify_language.py   # grade/year/boundary
docker compose ... exec backend python seeds/demo_language.py       # 50 NEW + 50 ENROLLED
docker compose ... exec backend python scripts/recalc_language.py   # 36% FAIL / 44% PASS
```

## Upload path

slug `topik`, columns: student_no (req), applicant_type/구분 (req NEW|ENROLLED),
topik_level/등급 (req 1-6), test_date (opt), test_type (opt). error_if_missing.
Commit returns a recalc block with `sub_results` (NEW + ENROLLED) + overall passed.

## Drift check
```
docker compose ... exec backend alembic revision --autogenerate -m "drift_check9"
```
Empty bodies -> delete; else paste.

## After this: all 5 quantitative indicators are complete.
Next natural slice: the `5개 지표 종합` summary endpoint (mandatory illegal-stay +
3-of-4 core, with language's NEW&ENROLLED AND) plus a `recalc_all` trigger.
