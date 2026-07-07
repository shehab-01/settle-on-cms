# SettleOn Phase 1-A — Handoff / Start Here

Paste this into a new chat (alongside `SettleOn_Project_Instructions_EN.md`). The
project memory (`MEMORY.md` → `phase1a-go-live.md`) also auto-loads in this repo.

## What this is
Multi-tenant SaaS for Korean university international offices — IEQAS certification
compliance. **Phase 1-A** = the 5 quantitative indicators (불법체류율 [mandatory],
중도탈락률, 등록금부담률, 한국법령이수율, 공인언어능력) + Excel upload + dashboards.

Stack: **FastAPI + async SQLAlchemy + Postgres** (local via docker-compose) backend;
**Next.js 16 app-router** frontend. Demo tenant slug `gangseo`, eval year **2026**.
**Auth is now LIVE** (Google OAuth, invite-only, access+refresh cookies) —
`get_current_tenant_id` resolves the **signed-in user's** tenant (403 for operators).
See "Auth" below. Backend needs `backend/.env` (GOOGLE_*, JWT_SECRET, FRONTEND_URL).

## The mission (two tracks)
1. **Make every dashboard page show REAL backend data** — except locked (`잠김`,
   Phase 1-B 정성지표) and planned (`예정`, Phase 1-C API/report). SMS/email/Google-auth
   still deferred (SMS/email; Google-auth is now DONE) — so all `*/alert` pages wait on SMS/email.
2. **Align uploads + calc to the CEO's official IEQAS v3 workbook** (the spec of record).

## Key conventions / gotchas
- **USE_MOCK seam** (`frontend/src/lib/api/client.ts`) defaults `true`. When a backend
  endpoint is proven, DELETE that client's `USE_MOCK` branch so it goes live regardless
  of the flag. Response models must match the existing TS row types field-for-field.
- **Rule engine** (`backend/api/services/rule_engine.py`): DB-driven thresholds, no
  hardcoding. Seeds normalize so **`passed=True` always means "meets the bar"**.
- **The backend can't run from the AI's environment** (needs docker/local Postgres).
  Changes are verified by `py -c "ast.parse(...)"` on backend + `npx tsc --noEmit` on
  frontend; the human applies migrations/seeds and tests in the app.
- Recalc runs on upload commit, on Settings save, and via `POST /admin/recalc-all`.
- Reset test data: `POST /admin/reset?confirm=yes` (keeps tenant baseline + rulebook +
  evidence; wipes students/uploads/results). PowerShell: `Invoke-RestMethod -Method Post`.
- `dc` alias (bash) = `docker compose -f docker-compose.yml -f docker-compose.local.yml`.
  In PowerShell define: `function dc { docker compose -f docker-compose.yml -f docker-compose.local.yml @args }`.

## DONE
**Live pages (real DB):** upload, settings (tenant-config GET/PUT), 5개 지표 종합, all 5
indicator **dashboards** (KPIs+badge), all 5 indicator **lists** + dropout risk, visa
list/expire, students roster + risk modal + **8-tab profile drawer**, home (위험학생 TOP5
+ 비자/국적 분포 charts), visa & nationality dashboards, **Operations 증빙자료** +
**History 제출자료** (editable evidence 관리대장).

**CEO workbook alignment — ALL 5 steps + templates:**
1. 불법체류 확정여부 (only 확정 counts) · 2. 등록금 등록여부 (미납 excluded) ·
3. 공인언어 competency_type (TOPIK/KIIP/세종/TOEFL) · 4. 법령교육 운영현황/이수자 split
(new `law_education_sessions`, **9th upload type**, 필수주제 rule) · 5. Student Master
enrichment (영문명/국적코드/학년/담당교수/담당자). Downloadable `frontend/public/templates/*.xlsx`
regenerated to official columns via `backend/scripts/make_templates.py`.

**Migrations 0011–0017** exist and must be applied (0017 = google_sub + refresh_tokens).

## Auth (Google OAuth — DONE)
Backend-driven Authorization-Code flow, **invite-only**, httpOnly access+refresh cookies
(rotation + reuse-revoke). 3-tier roles map to `users.role`: `super_admin` = SaaS operator
(NULL tenant → `/admin`), `admin` = 대학 관리자, `international_office_member` = 국제처 담당자.
- Backend: `config.py`, `api/security.py` (PyJWT), `api/routers/auth.py`
  (`/auth/google/login·callback·me·refresh·logout`); deps `get_current_user`→`require_active`
  →`get_current_tenant_id`(403 if NULL); real `require_operator`. `POST /users` (admin invites),
  operator create-tenant takes `admin_email` (creates the admin user). Audit writes now stamp
  `actor_user_id` so 감사로그 shows **who** (upload/recalc/counsel/evidence).
- Frontend: `middleware.ts` (cookie gate), `/login`, `/pending`, `AdminGuard`, axios
  `withCredentials`+401-refresh-retry, auth-store hydrated from `/auth/me` in `AppShell`
  /`AdminGuard`; header shows user + **university name** + logout.
- Config: `backend/.env` (see `.env.example`) + GCP OAuth client redirect URI
  `http://localhost:3030/auth/google/callback`. Deps added: `httpx`, `PyJWT`.
- Invite-only means first login matches an **existing** user row by email; unknown → 
  `/login?error=not_invited`. To grant yourself access, insert/point a `users` row at your
  Google email (operator = `ops@settleon.io` seed).

## APPLY (PowerShell, containers up)
```powershell
docker compose -f docker-compose.yml -f docker-compose.local.yml exec backend alembic upgrade head
docker compose -f docker-compose.yml -f docker-compose.local.yml exec backend python scripts/make_sample_uploads.py
docker compose -f docker-compose.yml -f docker-compose.local.yml exec backend python seeds/evidence.py
docker compose -f docker-compose.yml -f docker-compose.local.yml exec backend python seeds/counseling.py  # AFTER student-info upload
docker compose -f docker-compose.yml -f docker-compose.local.yml exec backend python seeds/users.py       # operator + tenant users
# NOTE: rebuild backend first when deps change: `dc build backend && dc up -d backend` (httpx/PyJWT).
# Migration 0017 (google_sub + refresh_tokens) is part of `alembic upgrade head`.
```
(`seeds/counseling.py` needs the sample roster to exist — run it after uploading the
student-info sample, and re-run after any `POST /admin/reset`.)
Then verify calculations end-to-end via **`backend/docs/calc-check.md`** (clean DB →
Settings baseline enrollment 10 / tuition 4,000,000 → upload the 9 sample files in order).

## NOT DONE (remaining)
- **Operations:** 알림발송 이력, 민원 이력 (공지사항 = disabled by product decision)
  (상담 이력 + 감사로그 now LIVE — `GET /operations/counsel|/audit`. 상담 also has
  staff create-in-UI `POST /operations/counsel` [student-search dialog]; counsel
  demo-seeded via `seeds/counseling.py`, audit populated at runtime by upload/recalc.)
- **History:** 연도별 결과, 보완요청, 조치내역
- **국적별 심층분석** (Users 사용자 관리 now LIVE + new SaaS-operator console `/admin`)
- **Trend/추이 charts** on every dashboard — static; need a snapshot-history table
- **Home demo showcase** (readiness/status/todo) — kept as demo; keep-vs-derive decision
- **Alert-send pages** (8) — deferred with SMS/email/Google-auth
- Visa change/extension/appointment — **dropped** (not in the CEO data model)

## Source-of-truth docs
- **`docs/go-live-status.md`** — living URL-by-URL status tracker (update it as you go)
- **`backend/docs/calc-check.md`** — verification runbook + expected numbers
- Project memory: `MEMORY.md` → `phase1a-go-live.md` (auto-loaded)
