# Step 3b (path fix): visa flip belongs in data/visa.ts

The earlier zip placed the flipped visa service at
`frontend/src/lib/api/visa.ts` — WRONG. The visa service is not split like
illegal-stay/dropout; getters + generators + static data all live in
`frontend/src/data/visa.ts` (the file pages import getVisaList/getVisaExpireList
from). So the orphan file had no effect and the visa screens stayed on mock.

## Apply

1. DELETE the orphan (nothing imports it):
   `frontend/src/lib/api/visa.ts`
2. OVERWRITE the real service with the flipped version:
   `frontend/src/data/visa.ts`  (getVisaList + getVisaExpireList now call the
   backend; generators + VISA_FLOW/CHANGE/EXTENSION/APPOINTMENT kept as-is)

(illegal-stay was already correct at `frontend/src/lib/api/illegal-stay.ts` and
is showing live data — leave it.)

## Verify

- 비자 → 명단 (dashboard/visa/list): should now show the ~7 uploaded visa records
  (e.g. 20260001..) instead of the mock 60 / "전체 847명".
- 비자 → 만료임박 (dashboard/visa/expire): visas within 90 days, tone by dday.

## Known cosmetic (separate)

The 불법체류 위험군 page subtitle still reads "총 23명" (hardcoded in the page),
though the table correctly shows the real rows ("3 / 3명 표시"). Fixing that needs
dashboard/illegal-stay/risk/page.tsx — a later touch-up.
