# Frontend integration — Step 3c: summary screen live (5개 지표 종합)

The 정량지표 5종 종합 현황 page now shows the real certification verdict from
GET /indicators/summary (mandatory illegal-stay + 3-of-4 core, language = NEW &
ENROLLED). Same layout as before — meter rows, the "N / 5 충족" pill, the info
notice — just fed by live data.

## Files

NEW:
- `frontend/src/lib/api/indicators.ts` — getCertificationSummary() +
  CertificationSummary/SummaryIndicator types (mirror the backend 1:1).

OVERWRITE:
- `frontend/src/app/(dashboard)/dashboard/indicators/page.tsx` — was fully static;
  now a client component that fetches the summary and renders it.

## Behavior

- Pill: "N / 5 충족" where N = (illegal-stay passed?1:0) + core passed_count;
  green if certified, amber if not.
- Bars: fuller = better. Higher-is-better (tuition/law/language) fill by value;
  lower-is-better (illegal-stay/dropout) fill by (100 - value). Color green if
  passed, amber if not (uses only --green/--amber, like the original).
- language row shows "신입 X% · 재학 Y%", colored by the overall language pass
  (NEW & ENROLLED).
- Any indicator with no result yet renders "데이터 없음" (grey, empty bar) — honest
  about what's been uploaded, no fake pass/fail.

## IMPORTANT — what you'll see now vs. full

Your DB currently only has illegal-stay data (from the Step-1/2 test uploads).
dropout/tuition/law/topik were reset and not re-uploaded, so the summary will show:
  기본요건: 불법체류율 0.80% (green), 핵심지표: all 데이터 없음, pill "1 / 5 충족" amber.

That is CORRECT. To see the full verdict, either:
- upload dropout/tuition/law-education/topik via the UI (each commit recalcs), OR
- re-seed the demo and recalc everything:
  ```
  docker compose ... exec backend python seeds/demo_gangseo.py
  docker compose ... exec backend python seeds/demo_dropout.py
  docker compose ... exec backend python seeds/demo_law_education.py
  docker compose ... exec backend python seeds/demo_tuition.py
  docker compose ... exec backend python seeds/demo_language.py
  docker compose ... exec backend python scripts/recalc_all.py
  ```
  Then the summary shows illegal 2.40%? (depends on data) + dropout/tuition/law
  pass + language fail → "4 / 5 충족".

The summary is a single GET (no recalc). If it looks stale after a threshold
change, run POST /admin/recalc-all.

## Verify

Open 정량지표 → 5개 지표 종합 (dashboard/indicators). Expect the live verdict; with
only test data, 불법체류율 shows and core rows show 데이터 없음.

## Reminder

Route-group path has parentheses: (dashboard). Make sure the overwrite lands at
frontend/src/app/(dashboard)/dashboard/indicators/page.tsx (not a new folder).
