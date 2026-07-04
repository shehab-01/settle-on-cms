# Slice 02 — Illegal-stay seed + judgment engine

Build-order step 2. Migrates the hardcoded illegal-stay table out of the
frontend mock and into the DB, and ports the judgment logic to Python.

## Files

- `api/services/rule_engine.py` — DB-driven judgment engine (compare, ratio,
  resolve_threshold, classify_risk, evaluate_illegal_stay).
- `seeds/illegal_stay.py` — idempotent seed: 1 indicator, 26 thresholds, 1 risk
  rule. Thresholds transcribed verbatim from `frontend/src/lib/rule-engine.ts`.
- `scripts/verify_illegal_stay.py` — proves the engine is verdict-identical to
  the frontend across ~1,000 cases.

No migration (uses slice-01 tables), no endpoint, no persistence yet — those
arrive in the illegal-stay data slice (step 4), once the input table exists.

## Run order (inside the backend container)

```
# 1. Seed
docker compose -f docker-compose.yml -f docker-compose.local.yml \
    exec backend python seeds/illegal_stay.py
# -> "Seeded ILLEGAL_STAY: 1 indicator, 26 thresholds ..., 1 risk rule(s)."

# 2. Verify parity with the frontend
docker compose -f docker-compose.yml -f docker-compose.local.yml \
    exec backend python scripts/verify_illegal_stay.py
# -> "ALL CASES MATCH — backend engine is verdict-identical to the frontend."
```

Files are picked up live via the ./backend:/app volume mount — no rebuild or
restart needed (no new dependencies).

## Divergences from the CEO pseudo-code (matching the SHIPPED frontend)

The frontend `runSimulation` is the contract; where it differs from the CEO doc,
the frontend wins because it is what the demo runs.

1. **Uniform `passed` convention.** NOT_CERTIFIED rows are seeded with `LT` and
   the same numeric thresholds (2/3/5/8), so `passed=True` means "below the
   failure line = OK" for both CERTIFIED and NOT_CERTIFIED. The CEO note's
   "passed = deficiency-met" inversion is deliberately NOT used. (Gangseo is
   CERTIFIED, so the NOT_CERTIFIED path isn't exercised in the demo, but the
   rows are seeded so the simulator's cert-status toggle stays correct.)

2. **Risk precedence.** `ratio >= 5% -> INVESTIGATION_RISK` is checked first
   (even for COUNT-judged small schools), then `!passed -> CERTIFICATION_RISK`,
   then `NORMAL`. This matches the frontend and is the more MOE-correct ordering
   (>=5% = field-investigation subject, universally). The CEO's
   `classifyRiskStatus` COUNT-override would instead return CERTIFICATION_RISK
   first and disagree at >=5% for small schools.

   The 5% threshold lives in `risk_status_rules` (data-driven). CERTIFICATION_RISK
   is derived from the indicator's own `passed`, whose threshold already lives in
   `indicator_thresholds` — so nothing is hardcoded.

## Effective-year resolution

Illegal-stay thresholds don't vary by year in the CEO doc, so they're seeded at
`effective_year = 2025` and the engine resolves `effective_year <= eval_year`
(latest wins). A 2026 evaluation therefore uses the 2025 standard. This is the
`<= evalYear` matching flagged in slice 01, now implemented.

## Next

Illegal-stay data slice (step 4): the `illegal_stay_confirmations` input table +
students + recalc that calls `evaluate_illegal_stay` and upserts
`indicator_results`, then flip `USE_MOCK=false` for `/illegal-stay/*`.
