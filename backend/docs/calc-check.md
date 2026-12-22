# Calculation check — clean DB → upload → verify (10-student mixed scenario)

A hand-verifiable end-to-end test of the judgment engine. Everything below assumes
the demo tenant (`gangseo`) already exists.

**Automated:** `python scripts/verify_calc_check.py` runs this whole scenario
(reset → baseline → 9 uploads → recalc → summary) through the same service code
path as the API and asserts every number below. Run it after any engine change.

## Baseline this scenario needs

Set in **대학 기준 설정 (Settings)** — this persists via `PUT /tenant/config`:

| Field | Value |
|---|---|
| 학교유형 | 4년제 (4YEAR) |
| 인증상태 | 인증유지대학 (CERTIFIED) |
| 대학 소재지 | 수도권 (METRO) |
| 재적 외국인학생 수 | **10** |
| 신입 유학생 수 | **3** |
| 평가연도 | **2026** |
| 국내학생 1인 평균 순등록금 | **4000000** |

편람 denominators: 중도탈락률·법령이수율·**언어(재학)** divide by `재적 외국인학생 수`
(10); **언어(신입)** divides by `신입 유학생 수` (3 — falls back to the uploaded NEW-row
count when unset). None of the ratio indicators divide by the number of rows you upload.

## Steps

```
# 0. (once) migrate + seed the rulebook (incl. RELAXED rows + banded risk rules)
docker compose ... exec backend alembic upgrade head
docker compose ... exec backend python seeds/illegal_stay.py   # 32 thr + 5 risk rules
docker compose ... exec backend python seeds/dropout.py        # 12
docker compose ... exec backend python seeds/tuition.py        # 12
docker compose ... exec backend python seeds/law_education.py  # 6
docker compose ... exec backend python seeds/language.py       # 21

# 1. CLEAR uploaded + computed data (keeps tenant baseline + rulebook):
#    대학 기준 설정 → 위험 구역 → 데이터 초기화 (school admin, password + "초기화"; backs up first).
#    The API call is POST /admin/reset with {"password": "...", "confirm": "초기화"} as that admin.

# 2. set the baseline in the Settings screen (table above) and 저장

# 3. regenerate the matching sample files, then upload student-info FIRST
docker compose ... exec backend python scripts/make_sample_uploads.py
```

Then in **엑셀 업로드 (/dashboard/upload)** upload in this order (학번 must exist first):

```
student-info → topik → visa → attendance → illegal-stay → tuition
             → law-session → law-education → dropout
```
(⚠️ **law-session before law-education** — the completion rate only counts completions
tied to a 차수 that covered the mandatory topics, so the sessions must exist first.)

Each indicator file shows its 재계산 (recalc) result right after 업로드 확정. The
files intentionally include one unknown-학번 row each (shows as 1 오류) and the
student-info file has one bad-email row — that's the validation demo.

## Expected results

| Indicator | Math | Verdict |
|---|---|---|
| 불법체류율 | 1명, COUNT(≤1 for <50 enrolled) | **PASS** · 위험상태 **NORMAL** |
| 중도탈락률 | 2 / 10 = 20% (certified <8%) | **FAIL** |
| 한국법령이수율 | 6 / 10 = 60% (≥60%) | **PASS** |
| 등록금부담률 | 3,280,000 / 4,000,000 = 82% (METRO ≥80%) | **PASS** |
| 공인언어능력 | NEW 2/3 = 66.7% PASS · ENROLLED **1/10 = 10%** FAIL | **FAIL** (both must pass) |

**Certification summary** (`/dashboard/indicators` or `GET /indicators/summary`):
mandatory illegal-stay **passes**, but only **2 of 4** core indicators pass (need 3)
→ **NOT CERTIFIED**.

### What each sample row proves

- **위험상태 NORMAL, not INVESTIGATION_RISK** — the investigation ratio rules are
  banded to the 실태조사 기준 (4YEAR ≥30명 → ≥5%; 전문대/대학원대 30~300 → ≥8%,
  ≥300 → ≥5%). A 10-student school sits in the COUNT band, so 1/10 = 10% does
  **not** trigger the flag anymore; the old blanket ≥5% rule was a mislabel.
- **미확정 제외** — the illegal-stay sample has 1 확정 + 1 미확정; only 확정 counts,
  numerator stays 1. Dates sit inside the 최근-1년 window ('25.7.1–'26.6.30 for
  eval 2026) — out-of-window rows would be excluded by the date filter.
- **중도탈락 window** — dropout dates (2025-11-01, 2026-01-10) sit inside the 편람
  window '25.3.1–'26.2.28; rows outside it would not count.
- **필수주제 제외** — 7 students marked 이수완료, but one completed only the 비필수
  차수 2 (일반 생활법률) → excluded, numerator is **6**, not 7.
- **미납 제외** — tuition has 5 등록 + 1 미납; the 미납 row is excluded (else the
  average would fall to ~68% and FAIL).
- **생활비지원 carve-out** — one student's 장학금 920,000 includes 생활비지원
  200,000 (기숙사비 대납): effective 장학금 = 720,000, so the net stays 3,280,000.
  Without the carve-out the ratio would wrongly drop below 82%.
- **대체 인정 등급 게이트** — one NEW student qualifies via **KIIP 5단계** (인정등급
  column). Alternatives now count only at the 편람 level (KIIP 단계/사전평가 점수,
  세종 과정, TOEFL 530/iBT 59) — a KIIP 2단계 would no longer sneak through.
- **언어 분모** — ENROLLED divides by 재적 (10 → 10%), not by uploaded rows;
  NEW divides by 신입 유학생 수 (3 → 66.7%).
- **완화 기준 (not exercised here)** — if the mandatory band ever fails while
  중도탈락률 passes, the summary re-tests against the RELAXED rows
  (<3%, 재적 200명 미만 시 <4%) per 편람 p.18 and reports `mandatory.relaxed`.

## Where each page's data comes from now (live)

- `/dashboard/indicators` — `GET /indicators/summary` (the 5-지표 verdict)
- `/dashboard/illegal-stay` — summary + `GET /indicators/trends` (기준/산출값 비교표도 live)
- `/dashboard/dropout/list` · `/risk` — `GET /dropout/list` · `/dropout/risk`
- `/dashboard/tuition/list` — `GET /tuition/list`
- `/dashboard/law-education/list` — `GET /law-education/list`
- `/dashboard/language/list` — `GET /language/list`
- `/dashboard/nationality/list` — `GET /nation/list`
- `/dashboard/visa/list` · `/expire`, `/dashboard/illegal-stay/risk`, `/dashboard/students` — already live
- `/dashboard` (home) — `GET /home/summary`: readiness score (0–20 per indicator
  from margin vs. threshold, pass ≥13 / fail ≤12, mandatory-fail caps the total
  at 59 — rubric in `api/services/home.py`), 4-tier status, 오늘 해야 할 일
  counts, 다음 조치. Default scenario is 실데이터; the 안정/주의/위험 demo
  presets remain as explicit overrides. With this dataset the expected score is
  **16+0+14+13+0 = 43/100**, status `warning` — asserted by
  `python scripts/verify_home_summary.py`.

- `/dashboard` 업무 타임라인 — `GET /home/timeline` (rolling 30 days, open
  to-dos only): derived dates (법령교육 차수, 방문예약, 비자변경, 보완요청
  마감, 체류만료) + compliance_milestones (annual IEQAS cycle,
  `seeds/compliance_milestones.py`) + user to-dos.
- `/dashboard/calendar` 업무 캘린더 — `GET /home/calendar?from&to` (same 3-layer
  merge over a month, incl. completed to-dos) + shared-office to-do CRUD
  (`POST/PATCH/DELETE /home/events`; tenant_events carries done/done_at/note).
  Month grid + day modal; derived/compliance shown as read-only context.

Still static (a later pass): alert-send pages, operations KPI headers.
