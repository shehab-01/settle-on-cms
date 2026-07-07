# Frontend integration — Step 3a/3b: flip illegal-stay + visa read screens

The 불법체류 위험군 roster and the visa list / expiry screens now read live data.
No backend change — the routers were built against the frontend types back in
slice 04, so these are pure mock-branch removals (no mapping).

## Files (OVERWRITE)

- `frontend/src/lib/api/illegal-stay.ts` — getIllegalRiskList() now calls
  GET /illegal-stay/risk directly (returns IllegalRiskRow[]).
- `frontend/src/lib/api/visa.ts` — getVisaList() and getVisaExpireList() now call
  GET /visa/list and GET /visa/expire. Generators + static reference data
  (VISA_FLOW / VISA_CHANGE / VISA_EXTENSION / VISA_APPOINTMENT) are kept as-is
  (those screens have no backend yet).

USE_MOCK stays true globally; every other screen keeps mocking.

## What each endpoint returns (already matches the frontend type)

- /illegal-stay/risk → confirmed overstays (red, expDateDanger) + students within
  60 days of visa expiry (amber, "체류만료임박(N일)"), each with a {label, tone} pill.
- /visa/list → every student's current visa (id, name, nation, visa, expDate).
- /visa/expire → visas expiring within 90 days, with dday + tone
  (<=30 red, <=60 orange, else amber).

## Data note

Your DB currently holds the Step-1/2 test uploads (≈10 students, 7 visa records,
2 confirmations), not the full demo set. So these screens will show that smaller
real dataset — e.g. the risk roster shows the 2 confirmed + a couple near-expiry.
To see richer data, upload more via the UI or re-seed the demo
(seeds/demo_gangseo.py + demo_visa.py) — the screens reflect whatever is in the DB.

## Verify in the browser (frontend :2020, backend :3030)

1. 불법체류 → 위험군 (dashboard/illegal-stay/risk): shows confirmed (red) +
   near-expiry (amber) rows from real data.
2. 비자 → 명단 (dashboard/visa/list): shows the 7 uploaded visa records.
3. 비자 → 만료임박 (dashboard/visa/expire): shows those within 90 days, tone by dday.

If a screen is empty, that's correct if no matching data exists yet — upload a
visa file or seed demo data. Network/CORS errors show in the browser console.

## Next (Step 3c)

Summary screen (dashboard/indicators/page.tsx): no api/data file exists, so this
is a new service (map GET /indicators/summary) + a page rewrite — its own step.
