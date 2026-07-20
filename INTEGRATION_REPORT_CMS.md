# Integration Report — settle-on-CMS → SettleOn

> Investigation-only report. **No code was changed.** Every claim below is backed by a file
> path + code snippet. Goal: understand what it takes to merge this
> 교육국제화역량 인증관리 (IEQAS certification-management) app into the larger **SettleOn**
> platform, where SettleOn becomes the shell + single login and this app becomes an embedded
> module that trusts an externally-supplied identity + tenant.

**Stack:** Next.js 16 (App Router, port 2020) + FastAPI (port 3030) + Postgres 16, behind Caddy
(same-origin `/api/*` → backend). ORM: SQLAlchemy 2 async (psycopg v3). Migrations: Alembic (23
revisions). Frontend HTTP: axios with `withCredentials`. Auth today: **this app's own** backend-driven
Google OAuth issuing httpOnly-cookie JWT sessions.

**The single most important finding:** this app is **already multi-tenant**. Every domain table has a
`tenant_id`, every dashboard query filters by it, and **all** tenant scoping funnels through one
FastAPI dependency, [`get_current_tenant_id`](backend/api/deps.py#L54), which reads `user.tenant_id`
off the session JWT. The integration is therefore *not* a multi-tenant refactor — it is a **swap of
one identity seam**. The hard risk (single-school assumptions in queries) does **not** exist.

---

## 1. AUTH — what needs to be ripped out / replaced

### 1.1 How the current Google auth works, end to end

It is a **backend-driven OAuth Authorization-Code flow**. The browser never talks to Google directly
for tokens; the FastAPI backend does the code exchange and issues its own session cookies.

**Login → callback** ([backend/api/routers/auth.py](backend/api/routers/auth.py)):

- `GET /auth/google/login` builds a signed `state` JWT and 302-redirects to Google consent
  ([auth.py:78-92](backend/api/routers/auth.py#L78-L92)).
- `GET /auth/google/callback` exchanges the `code` server-to-server, decodes the Google `id_token`,
  validates `aud`/`iss`/`email_verified`, then **matches the user by email** (invite-only) and issues
  the session ([auth.py:95-161](backend/api/routers/auth.py#L95-L161)):

```python
email = claims.get("email")
user = await session.scalar(select(User).where(User.email == email))
if user is None:
    return _login_error("not_invited")  # invite-only
...
access, refresh = await _issue_session(session, user)
if user.status == "pending":   dest = "/pending"
elif user.role == "super_admin": dest = "/admin"
else:                            dest = "/dashboard"
resp = RedirectResponse(_frontend(dest), status_code=302)
set_auth_cookies(resp, access=access, refresh=refresh)
```

**Tokens issued** ([backend/api/security.py](backend/api/security.py)): HS256 JWTs signed with
`config.JWT_SECRET`. Three `typ`s — `access` (15 min), `refresh` (14 days), `state` (OAuth CSRF). The
access token embeds identity + tenant in its claims ([security.py:25-34](backend/api/security.py#L25-L34)):

```python
def encode_access(*, user_id: str, role: str, tenant_id: str | None) -> str:
    payload = {"typ": "access", "sub": user_id, "role": role, "tid": tenant_id, ...}
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)
```

**Refresh rotation + reuse detection** is real: one `refresh_tokens` row per issued refresh JWT; a
presented-but-already-revoked `jti` revokes all of the user's tokens
([auth.py:186-225](backend/api/routers/auth.py#L186-L225), table in
[models/foundation.py:120-142](backend/models/foundation.py#L120-L142)).

**Tokens validated** ([backend/api/deps.py](backend/api/deps.py)): every protected route resolves the
user from the `access_token` cookie:

```python
async def get_current_user(request, session=Depends(get_db)) -> User:
    token = request.cookies.get(config.ACCESS_COOKIE_NAME)   # "access_token"
    if not token: raise HTTPException(401, "not authenticated")
    payload = decode_token(token)                             # verifies signature+exp
    if payload.get("typ") != "access": raise HTTPException(401, ...)
    user_id = uuid.UUID(payload["sub"])
    user = await session.get(User, user_id)                   # DB lookup
    return user
```

Config is env-driven ([backend/config.py](backend/config.py),
[backend/.env.example](backend/.env.example)): `GOOGLE_CLIENT_ID/SECRET/REDIRECT_URI`, `JWT_SECRET`,
`FRONTEND_URL`, and cookie flags (`COOKIE_SECURE/SAMESITE/DOMAIN`).

### 1.2 How the frontend authenticates to the backend

Pure **httpOnly-cookie sessions** — no token is ever read in JS. A single axios instance sends cookies
cross-origin and transparently refreshes on 401 ([frontend/src/lib/axiosInstance.ts](frontend/src/lib/axiosInstance.ts)):

```ts
export const axiosInstance = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL,   // e.g. https://<host>/api
  withCredentials: true,                       // sends access_token / refresh_token cookies
});
// response interceptor: on 401 → POST /auth/refresh once, replay; on failure → window.location = "/login"
```

Identity calls ([frontend/src/lib/api/auth.ts](frontend/src/lib/api/auth.ts)):
`getMe()` → `GET /auth/me`, `logout()` → `POST /auth/logout`.

Route/role gating happens in three client places:
- `src/middleware.ts` — edge gate: redirect to `/login` if the `refresh_token` cookie is absent
  (matches `/dashboard*`, `/admin*`). Does **not** decode the JWT.
- `AppShell` ([frontend/src/components/layout/app-shell.tsx](frontend/src/components/layout/app-shell.tsx))
  — calls `getMe()` on mount, routes `pending`→`/pending`, `super_admin`→`/admin`, hydrates
  `useAuthStore`; 401 → `/login`.
- `AdminGuard` ([frontend/src/components/auth/admin-guard.tsx](frontend/src/components/auth/admin-guard.tsx))
  — same for `/admin`, requires `role === "super_admin"`.

### 1.3 Exactly what to remove / bypass to trust an EXTERNAL identity (SettleOn)

The whole system reduces to **two backend seams** and a set of **frontend files to retire**. Because
identity resolves to a `User` row and tenant resolves to `user.tenant_id`, you only need to change
*how those two are populated*, not the ~180 call sites that use them.

**Backend — the two seams (in [backend/api/deps.py](backend/api/deps.py)):**

| Dependency | Today | Under SettleOn |
|---|---|---|
| `get_current_user` | Decodes this app's `access_token` cookie JWT, looks up `User` by `sub` | Read a SettleOn-signed token / signed header (e.g. `Authorization: Bearer <settleon-jwt>` or a gateway-signed `X-SettleOn-*` header), verify against SettleOn's key, resolve/JIT-provision the local `User` by a stable external id or email |
| `get_current_tenant_id` | Returns `user.tenant_id`; 403 if NULL | Return the tenant SettleOn asserts for the request (mapped to a local `tenants.id`) |

Everything downstream (`require_active`, all routers) keeps working unchanged if these two return the
same shapes.

**Backend — code that assumes this app's own auth and must be removed/bypassed or made inert:**

1. **`backend/api/routers/auth.py` (entire router)** — Google login/callback + `/auth/refresh` +
   `/auth/logout`. `/auth/me` may be kept as a thin "who am I" that reflects the SettleOn-provided
   identity, but the OAuth + refresh-rotation machinery is retired.
2. **`backend/api/security.py`** — `encode_access/refresh/state`, cookie set/clear helpers. The JWT
   *decode* path is replaced by SettleOn-token verification.
3. **`refresh_tokens` table + rotation logic** (`_issue_session`, reuse detection) — obsolete once
   SettleOn owns sessions.
4. **`users.google_sub`** and the invite-by-email matching — SettleOn becomes the identity source;
   local `users` becomes a projection/authorization table (role + tenant binding), not a login store.
5. **OAuth config** in `config.py`/`.env` (`GOOGLE_*`, `JWT_SECRET`, cookie flags) — replaced by
   SettleOn key/issuer config.
6. **CORS/cookie same-origin assumptions** ([backend/main.py:54-66](backend/main.py#L54-L66),
   [backend/config.py:50-56](backend/config.py#L50-L56)) — revisit for the SettleOn origin/gateway.

**Frontend — files that assume this app's own login and get RETIRED:**

| File | Role |
|---|---|
| `src/app/login/page.tsx` | Google-login card linking to `${API}/auth/google/login` |
| `src/app/pending/page.tsx` | "awaiting approval" screen |
| `src/middleware.ts` | `refresh_token`-cookie route gate |
| `src/lib/api/auth.ts` | `getMe()` / `logout()` (`/auth/me`, `/auth/logout`) |
| `src/components/auth/logout-button.tsx` | logout → `/login` |
| `src/components/auth/admin-guard.tsx` | client role gate via `getMe()` |
| `/auth/refresh` + redirect logic in `src/lib/axiosInstance.ts` | this app's session model (the axios instance itself is reused) |
| `getMe()`/redirect blocks in `src/components/layout/app-shell.tsx` | auth hydration |
| `src/stores/auth-store.ts` | zustand identity store — rehydrate from SettleOn instead of `getMe()` |

> **Stale-comment caution:** several backend docstrings still read *"Phase 1-A has no auth; the tenant
> is the demo resolver"* ([admin.py:2-5](backend/api/routers/admin.py#L2-L5),
> [tenant.py:8](backend/api/routers/tenant.py#L8)). These are **out of date** — the code as written
> fully depends on `get_current_tenant_id`/`require_active`. Trust the code, not the comment.

---

## 2. TENANT / SCHOOL SCOPING — (the biggest risk, and it is *low*)

### 2.1 Single-tenant or multi-tenant today? → **Multi-tenant.**

There is a first-class `tenants` table ([backend/models/foundation.py:24-64](backend/models/foundation.py#L24-L64)).
A tenant row *is* the university's certification baseline (`school_type`, `certification_status`,
`region`, `enrollment_count`, `domestic_avg_net_tuition`, `eval_year`) that anchors every Rule-Engine
judgment:

```python
class Tenant(Base, TimestampMixin):
    __tablename__ = "tenants"
    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, ...)
    slug: Mapped[str]  = mapped_column(String(50), unique=True)
    name: Mapped[str]  = mapped_column(String(200))
    school_type: Mapped[str]; certification_status: Mapped[str]; region: Mapped[str]
    enrollment_count: Mapped[int]; domestic_avg_net_tuition: Mapped[Decimal | None]
    new_student_count: Mapped[int | None]; eval_year: Mapped[int | None]
```

Users belong to a tenant (nullable — NULL = platform operator)
([foundation.py:67-95](backend/models/foundation.py#L67-L95)), and there is already a **cross-tenant
operator console** (`/admin/tenants`) gated to `super_admin` with `tenant_id = NULL`
([backend/api/routers/operator.py](backend/api/routers/operator.py)). Onboarding new universities is a
first-class flow (`POST /admin/tenants`). **The system was built SaaS-multi-tenant from day one.**

### 2.2 Is a specific school (강서대학교) hardcoded anywhere?

**Not in any query or business logic.** Every reference is either demo/seed data or a frontend display
string. Full list of hardcoded 강서/gangseo references found:

| Location | Nature | Impact on integration |
|---|---|---|
| [backend/seeds/demo_gangseo.py](backend/seeds/demo_gangseo.py) | Demo seed: creates `slug="gangseo", name="강서대학교"` tenant + 5 demo students | None — demo data only; not shipped logic |
| Other `backend/seeds/demo_*.py`, `backend/scripts/*`, `backend/docs/*` | Seed/verify scripts referencing the demo tenant | None — dev tooling |
| [frontend .../dashboard/page.tsx:17](frontend/src/app/(dashboard)/dashboard/page.tsx#L17) | `subtitle="강서대학교 · 2026년 평가 기준 · Phase 1-A"` — **hardcoded page header** | Must become dynamic from `tenant_name` (from `/auth/me` today / SettleOn tenant) |
| [.../visa/alert/page.tsx:47](frontend/src/app/(dashboard)/dashboard/visa/alert/page.tsx#L47) | `defaultSubject="[강서대학교 국제처] 체류기간 만료 안내"` | Alert-template default; parametrize by tenant name |
| [.../dropout/alert/page.tsx:21-23](frontend/src/app/(dashboard)/dashboard/dropout/alert/page.tsx#L21-L23) | Hardcoded 강서대학교 in alert subject + body | Same |
| [.../tuition/alert/page.tsx:18](frontend/src/app/(dashboard)/dashboard/tuition/alert/page.tsx#L18) | Hardcoded in alert subject | Same |
| [.../law-education/alert/page.tsx:18](frontend/src/app/(dashboard)/dashboard/law-education/alert/page.tsx#L18) | Hardcoded in alert subject | Same |
| [frontend/src/components/language/lang-alert-form.tsx:40](frontend/src/components/language/lang-alert-form.tsx#L40) | Hardcoded in alert body | Same |

So the only *shipping-code* 강서대학교 leakage is **cosmetic** (the dashboard subtitle + alert-message
templates). The data model, queries, and computations are fully tenant-parametric.

Additionally: **`EVAL_YEAR = 2026` is hardcoded** in
[backend/api/routers/students.py:37](backend/api/routers/students.py#L37) for risk scoring (other
routers correctly use `tenant_eval_year()`). Not a school hardcode, but a per-tenant value that is
pinned in one place — worth normalizing.

### 2.3 Do the dashboard queries filter by tenant, or assume one institution?

**They all filter by `tenant_id`.** Confirmed in the compute layer:

- Readiness score / 5-indicator verdict ([backend/api/services/summary.py:117-131](backend/api/services/summary.py#L117-L131)):
  ```python
  async def certification_summary(session, *, tenant_id, eval_year) -> dict:
      tenant = await session.get(Tenant, tenant_id)
      rows = await session.execute(select(IndicatorResult).where(
          IndicatorResult.tenant_id == tenant_id,
          IndicatorResult.eval_year == eval_year))
  ```
- 위험학생 risk map — **every** signal query is tenant-filtered
  ([backend/api/services/risk.py:88-138](backend/api/services/risk.py#L88-L138)): overstay, dropout,
  visa, attendance, law-ed, TOPIK, and the student roster are each
  `.where(<Table>.tenant_id == tenant_id)`.
- 불법체류율/중도탈락률/등록금부담률/법령이수율/공인언어능력 numerators/denominators are produced by the
  recalc engine per tenant and stored in `indicator_results (tenant_id, eval_year, ...)`; the dashboard
  reads them back filtered by tenant.

There is **no query that assumes a single institution** and no global "the school" constant.

### 2.4 Is there a school/org table + school_id column on the relevant tables?

Yes — the org table is `tenants`, and the "school_id" column is `tenant_id`, present on **every**
domain table. Schema behind the main dashboard ([backend/models/domain.py](backend/models/domain.py),
[backend/models/operations.py](backend/models/operations.py),
[backend/models/rule_engine.py](backend/models/rule_engine.py)):

```
students(tenant_id FK→tenants, student_no, ...)          UNIQUE(tenant_id, student_no)
illegal_stay_confirmations(tenant_id, student_no, ...)   FK(tenant_id, student_no)→students
visa_records / visa_change_requests(tenant_id, ...)
dropout_records(tenant_id, student_no, ...)
law_education_completions / law_education_sessions(tenant_id, ...)
tuition_records(tenant_id, student_no, ...)
topik_scores(tenant_id, student_no, ...)
attendance_records(tenant_id, student_no, ...)
counseling_records(tenant_id, student_no, ...)
indicator_results(tenant_id, indicator_code, eval_year, applicant_type)  ← computed dashboard numbers
upload_batches / upload_mapping_profiles / evidence_items / complaints /
supplement_requests / tenant_events / action_records   ── all carry tenant_id
```

Child domain tables use a **composite FK `(tenant_id, student_no) → students(tenant_id, student_no)`**
and `ON DELETE CASCADE`, so a tenant's data is a clean, self-contained subtree (e.g.
[domain.py:103-108](backend/models/domain.py#L103-L108)).

**GLOBAL (no tenant_id) — MOE standards shared across universities**
([models/rule_engine.py:12-14](backend/models/rule_engine.py#L12-L14),
[models/risk.py](backend/models/risk.py),
[models/operations.py:200-224](backend/models/operations.py#L200-L224)):
`indicators`, `indicator_thresholds`, `risk_status_rules`, `risk_rules`, `compliance_milestones`.
These are rulebook config, seeded once per environment; they are correctly *not* tenant-scoped.

### 2.5 CRITICAL: how much assumes a single school → which endpoints need a school_id added?

**Answer: zero endpoints need a `school_id` parameter added — as long as SettleOn's identity carries
the tenant.** Every tenant-facing endpoint already derives tenant from `get_current_tenant_id`. The
scoping mechanism is uniform and complete; there is nothing to thread through.

There are only **two shapes** the integration can take:

- **(A) Identity carries tenant (recommended).** SettleOn asserts *user X of tenant Y* per request;
  `get_current_tenant_id` returns Y. **No router signatures change.** This mirrors exactly how the app
  works today.
- **(B) A trusted upstream selects tenant explicitly.** If SettleOn instead wants to call the API as a
  service on behalf of many tenants without a per-user identity, you would add a tenant selector.
  Today the **only** precedent for a caller-supplied tenant id is the operator console
  ([operator.py:171-176](backend/api/routers/operator.py#L171-L176)):
  ```python
  @router.get("/{tenant_id}/users", ...)
  async def tenant_users(tenant_id: str, _=Depends(require_operator)):
  ```
  Generalizing that to the dashboard/data routers would mean touching **all ~20 routers** — a large,
  risk-adding change. **Prefer (A).**

For completeness, if you *did* go with (B), the endpoints that would each need a `tenant_id`/`school_id`
input are every route in these routers (all currently `Depends(get_current_tenant_id)`): `home`,
`indicators`, `illegal_stay`, `dropout`, `tuition`, `law_education`, `language`, `nationality`, `visa`,
`students`, `student_records`, `uploads`, `evidence`, `history`, `operations`, `notifications`,
`tenant`, `users`, `admin`. (Full route list in §4.) Under approach (A) **none of them change.**

---

## 3. PAGES / FRONTEND — what moves into SettleOn

### 3.1 Route inventory

All routes are under `frontend/src/app`. Three top-level segments: the `(dashboard)` route group
(the product), and standalone `admin`, `login`, `pending`.

**A. Dashboard pages — MOVE into SettleOn's shell** (wrapped by
[`(dashboard)/layout.tsx`](frontend/src/app/(dashboard)/layout.tsx) → `AppShell`; URL drops the group
segment). By feature area:

- **Home / cross-cutting:** `/dashboard` (readiness score, todos, risk cards, charts, timeline),
  `/dashboard/calendar`, `/dashboard/indicators` (5-지표 종합), `/dashboard/settings`
  (대학 기준 설정), `/dashboard/upload` (Excel), `/dashboard/users` + `/dashboard/users/[id]`
  (tenant-scoped user mgmt).
- **불법체류 (illegal-stay):** `/dashboard/illegal-stay` + `/risk` `/alert` `/report`.
- **중도탈락 (dropout):** `/dashboard/dropout` + `/list` `/risk` `/alert`.
- **등록금부담 (tuition):** `/dashboard/tuition` + `/list` `/alert`.
- **한국법령 (law-education):** `/dashboard/law-education` + `/list` `/alert`.
- **공인언어 (language):** `/dashboard/language` + `/list` `/alert`.
- **비자 (visa):** `/dashboard/visa` + `/list` `/expire` `/change` `/extension` `/appointment` `/alert`.
- **국적 (nationality):** `/dashboard/nationality` + `/list` `/alert` `/analysis`.
- **학생 (students):** `/dashboard/students` + `/students/[id]`.
- **인증이력 (history):** `/dashboard/history` + `/docs` `/request` `/action`.
- **운영센터 (operations):** `/dashboard/operations` + `/alertlog` `/counsel` `/complaint` `/notice`
  `/audit`.

**B. Operator console — MOVE, but re-gate via SettleOn roles:** `/admin`
([admin/layout.tsx](frontend/src/app/admin/layout.tsx)) — platform-operator tenant management (onboard
universities, view per-tenant users). Has its **own** minimal chrome + `AdminGuard` + `LogoutButton`.
The role check moves to SettleOn's identity; the tenant-management UI is worth keeping.

**C. Auth / status pages — RETIRE** (SettleOn owns identity): `/login`
([login/page.tsx](frontend/src/app/login/page.tsx)) and `/pending`
([pending/page.tsx](frontend/src/app/pending/page.tsx)). Root `/` is just `redirect("/dashboard")`.

### 3.2 Shell / layout / nav to STRIP when embedding

Two layers:

- **Root layout** [src/app/layout.tsx](frontend/src/app/layout.tsx) — loads fonts + `<html>/<body>`.
  **Keep** the font wiring (not product chrome).
- **Dashboard layout** [src/app/(dashboard)/layout.tsx](frontend/src/app/(dashboard)/layout.tsx) —
  trivially delegates to `AppShell`.

**`AppShell`** ([src/components/layout/app-shell.tsx](frontend/src/components/layout/app-shell.tsx)) is
the chrome to strip. It renders the top `AppHeader`, a 208px `PrimarySidebar` + 184px contextual
`SecondarySidebar`, a mobile nav `Sheet`, global overlays (`StudentProfileDrawer`, `RiskScoreModal`,
`QuickActionFab`, `OnboardingDialog`), **and** runs the `getMe()` auth-hydration/redirect on mount.

Components stripped/replaced by SettleOn's own shell:
`app-header.tsx` (top bar: logo, "SettleOn / 교육국제화역량 인증관리 시스템" wordmark, `GlobalSearch`,
`NotificationBell`, `UserChip`, tenant chip, `LogoutButton`), `primary-sidebar.tsx`,
`secondary-sidebar.tsx`, `user-chip.tsx`, `global-search.tsx`, `notification-bell.tsx`,
`quick-action-fab.tsx`, `onboarding-dialog.tsx`, plus the separate header in `admin/layout.tsx`.

The **nav taxonomy** in [src/config/navigation.ts](frontend/src/config/navigation.ts) (`primaryNav` /
`secondaryNav`, keyed by `CertGroupId`, with `activeGroupFromPath()`) is the menu map SettleOn should
re-express in its own sidebar (or feed into it). Reusing it preserves the information architecture.

### 3.3 App-specific styling / design tokens to carry over

- **System:** Tailwind CSS **v4** (CSS-configured, no `tailwind.config.*`), shadcn/ui
  (`components.json`: style `radix-nova`, base `neutral`, CSS variables, lucide icons),
  `tw-animate-css`.
- **Fonts** ([src/app/layout.tsx](frontend/src/app/layout.tsx) +
  [src/app/globals.css](frontend/src/app/globals.css)): Playfair Display + Inter + **Noto Sans KR**;
  runtime body stack is **Korean-first** (`Pretendard, "Apple SD Gothic Neo", "Noto Sans KR", ...`) at
  `13.5px`.
- **Tokens** (all in [globals.css](frontend/src/app/globals.css), exposed as Tailwind utilities via
  `@theme inline`): brand primary **blue `#3b5bdb`**; the domain-specific **4-tier certification status
  palette** `--c-safe #2f9e44 / --c-watch #e8a317 / --c-warning #e8590c / --c-risk #d6336c`; chart
  colors `--chart-1..5`; slate ramp; layout rails `--rail-primary/-secondary`, `--header-h`. Light is
  the primary target (a placeholder `.dark` exists). Product components depend on these vars
  pervasively (`bg-blue`, `text-slate-500`, `bg-c-risk`, …) — **the whole `globals.css` token block +
  Korean fonts must be carried into SettleOn** to preserve the look.

### 3.4 Backend URL + mock mode

- **`NEXT_PUBLIC_API_URL`** — build-time inlined; read in exactly two places:
  [axiosInstance.ts](frontend/src/lib/axiosInstance.ts) (`baseURL`) and
  [login/page.tsx](frontend/src/app/login/page.tsx) (`${API}/auth/google/login`). Supplied as a Docker
  build-arg ([frontend/Dockerfile](frontend/Dockerfile)) — changing the host means a frontend
  rebuild+repush (per [DEPLOY.md](DEPLOY.md)).
- **`NEXT_PUBLIC_USE_MOCK`** ([src/lib/api/client.ts](frontend/src/lib/api/client.ts)) — defaults to
  `true` (seed data) in code; Dockerfile overrides to `false` (live backend). Every `lib/api/*` service
  branches on it. For SettleOn: set `NEXT_PUBLIC_USE_MOCK=false` and point `NEXT_PUBLIC_API_URL` at the
  backend behind SettleOn.

---

## 4. BACKEND / API INVENTORY

### 4.1 App organization

- **Entrypoint** [backend/main.py](backend/main.py) — one `FastAPI()` app, CORS from `FRONTEND_URL` +
  localhost, includes 22 routers with no extra prefix (each router owns its `prefix=`). Schema is owned
  by Alembic (the `create_all` in `lifespan` is commented out).
- **Routers** [backend/api/routers/](backend/api/routers/) — one module per feature; each declares
  `APIRouter(prefix="/...")`.
- **Dependencies** [backend/api/deps.py](backend/api/deps.py) — the 3-layer auth chain
  (`get_current_user` → `require_active` → `get_current_tenant_id`); `require_operator` lives in
  [operator.py:38-42](backend/api/routers/operator.py#L38-L42).
- **DB session** [backend/database.py](backend/database.py) — async SQLAlchemy engine (psycopg v3,
  `NullPool` for Neon-style serverless PG), `get_db()` yields a session and commits on success.
- **Services** [backend/api/services/](backend/api/services/) — `summary.py` (certification verdict +
  recalc-all + reset), `home.py` (readiness score rubric), `risk.py` (student risk map), `recalc.py`
  (per-indicator recompute), `rule_engine.py` (threshold resolution), `upload*.py` (Excel ingest).
- **Migrations** [backend/alembic/](backend/alembic/) — 23 revisions `0001`→`0023`, run by a `migrate`
  service before the backend boots ([DEPLOY.md](DEPLOY.md)); sync psycopg engine, `compare_type=True`
  ([alembic/env.py](backend/alembic/env.py)).

### 4.2 Full endpoint inventory

**Auth model:** unless noted, every route below is tenant-scoped via `Depends(get_current_tenant_id)`
(the caller's own tenant, from the JWT). `+active` = also `Depends(require_active)`. **No tenant-facing
route accepts a tenant/school id parameter.** Path/body params are always intra-tenant record ids
(`student_no`, `user_id`, `event_id`, …) additionally filtered by `tenant_id` in the query.

| Method + Path | Returns / does | Scoping |
|---|---|---|
| GET `/health`, GET `/` | health / root banner | none |
| GET `/api/v1/test/view-all` | **debug** — dummy agents | **none (no auth, no tenant)** — leftover; remove |
| GET `/auth/google/login` | 302 → Google consent | none |
| GET `/auth/google/callback` | code exchange, set cookies, redirect | none (public) |
| GET `/auth/me` | signed-in user (any status) | reports user's own tenant |
| POST `/auth/refresh` | rotate access+refresh | refresh cookie |
| POST `/auth/logout` | revoke jti + clear cookies | refresh cookie |
| **GET `/home/summary`** | **readiness score /100, 4-tier status, todo counts, next actions** | tenant |
| GET `/home/timeline` | 업무 타임라인 rolling window | tenant |
| GET `/home/calendar` | calendar merge over `from..to` | tenant |
| POST/PATCH/DELETE `/home/events[/{id}]` | shared to-do CRUD | tenant +active |
| **GET `/indicators/summary`** | **5개 지표 종합 "are we certified?"** | tenant |
| GET `/indicators/history/years` | 연도별 인증 결과 | tenant |
| GET `/indicators/trends` | per-indicator value series (추이) | tenant |
| POST `/indicators/history/import` | upsert past-year values from Excel | tenant +active |
| GET `/illegal-stay/risk` | 불법체류 위험군 명단 (overstay + near-expiry) | tenant |
| GET `/dropout/list` | 탈락 학생 명단 | tenant |
| GET `/dropout/risk` | 중도탈락 위험 예측 (attendance < 85%) | tenant |
| GET `/tuition/list` | per-student 실부담률 roster | tenant |
| GET `/law-education/list` | per-student 이수 여부 | tenant |
| GET `/language/list` | TOPIK record + required grade + below flag | tenant |
| GET `/nation/summary` / `/analysis` / `/list` | 국적 분포 / cross-table / roster | tenant |
| GET `/visa/summary` `/list` `/expire` `/flow` `/changes` `/extension` `/appointments` | visa dashboards & rosters | tenant |
| POST/PATCH/DELETE `/visa/changes[/{id}]`, PATCH `/visa/student/{student_no}` | visa-change + workflow edits | tenant +active |
| GET `/students/list` | 전체 학생 명단 + live risk score | tenant |
| GET `/students/search` | search by 이름/학번/국적 | tenant |
| **GET `/students/risk/top5`** | **오늘의 위험학생 TOP 5** | tenant |
| GET `/students/{sno}/risk` `/{sno}` `/{sno}/detail` | risk reasons / profile / full detail | tenant |
| POST `/students`, PATCH `/students/{sno}` | create / update student | tenant +active |
| PUT+DELETE `/students/{sno}/{visa\|illegal-stay\|dropout\|tuition\|law-education\|topik\|attendance}` | per-record edit + recalc (14 routes) | tenant +active |
| POST `/uploads/{template}/validate` `/commit`, GET `/uploads/history` | Excel preview / commit / 이력 | tenant (+active on commit) |
| GET `/evidence`, PATCH `/evidence/{id}` | 증빙자료 list / status | tenant (+active on patch) |
| GET/POST `/history/requests`, GET/POST `/history/actions` | 보완요청 / 조치내역 | tenant (+active on POST) |
| GET/POST `/operations/counsel` `/complaints`, GET `/operations/audit` | 상담 / 민원 / 감사로그 | tenant (+active on POST) |
| GET `/notifications` | live alert bell (visa+risk+indicator) | tenant |
| GET `/tenant/config`, PUT `/tenant/config` | 대학 기준 설정 baseline (+recalc all) | tenant (+active on PUT) |
| GET/POST `/users`, GET `/users/{id}`, PATCH `/users/{id}/verify` `/role` `/status` | tenant-scoped user mgmt | tenant |
| POST `/admin/recalc-all`, POST `/admin/reset` | recalc / destructive wipe — **own tenant only** | tenant (+active) |
| GET/POST `/admin/tenants` | **cross-tenant** list/onboard universities | **`require_operator`** |
| GET `/admin/tenants/{tenant_id}/users` | a university's users — **explicit tenant_id path param** | **`require_operator`** |

### 4.3 Which endpoints power the dashboard numbers vs the 위험학생/명단 lists

- **The 5 core certification numbers** (불법체류율, 중도탈락률, 등록금부담률, 법령이수율, 공인언어능력)
  are **not** produced by the per-domain routers. They all come from one service,
  [`certification_summary`](backend/api/services/summary.py#L117), surfaced via **`GET /indicators/summary`**,
  **`GET /home/summary`** (readiness /100 via [home.py service](backend/api/services/home.py)),
  `/indicators/trends`, and `/indicators/history/years`. The domain routers (`/dropout`,
  `/illegal-stay`, `/tuition`, `/law-education`, `/language`) return only the underlying **rosters/명단**.
  Distribution widgets `/visa/summary` and `/nation/summary` count directly.
- **위험학생 / 명단 (at-risk lists):** risk-scored students → `/students/list`, `/students/risk/top5`,
  `/students/{sno}/risk`, `/students/search` (backed by
  [risk.py::compute_risk_map](backend/api/services/risk.py#L76)); 불법체류 위험군 → `/illegal-stay/risk`;
  중도탈락 위험 → `/dropout/risk` (+ `/dropout/list`); 비자 만료 임박 → `/visa/expire` `/extension`
  `/appointments`; aggregated alert bell → `/notifications`.

---

## 5. DATA

### 5.1 DB / ORM / migration tool

Postgres 16, **SQLAlchemy 2 (async, psycopg v3)** ORM, **Alembic** migrations (23 revisions, run by a
`migrate` service on deploy). Single declarative `Base` in [database.py](backend/database.py);
[models/__init__.py](backend/models/__init__.py) imports every model so `Base.metadata` is complete for
autogenerate. UUID PKs (`gen_random_uuid()`), `NULLS NOT DISTINCT` unique indexes (PG15+).

### 5.2 Which tables migrate into SettleOn's Postgres vs stay here (queried via API)

Given the merge approach ("keep this FastAPI + Postgres running as-is; trust an external identity"),
the natural split is:

**Leave here, query via this API (all tenant-scoped domain + computed + ops data):**
`students`, `illegal_stay_confirmations`, `visa_records`, `visa_change_requests`, `dropout_records`,
`law_education_completions`, `law_education_sessions`, `tuition_records`, `topik_scores`,
`attendance_records`, `counseling_records`, `indicator_results` (the computed dashboard numbers),
`upload_batches`, `upload_mapping_profiles`, `evidence_items`, `complaints`, `supplement_requests`,
`tenant_events`, `action_records`, plus the GLOBAL rulebook (`indicators`, `indicator_thresholds`,
`risk_status_rules`, `risk_rules`, `compliance_milestones`). These are the app's core IP and have no
equivalent in a general platform — keep them local.

**Conceptually overlap with the SettleOn platform (reconcile identity/org, don't duplicate):**

| This app's table | Platform overlap | Recommendation |
|---|---|---|
| `users` ([foundation.py:67](backend/models/foundation.py#L67)) | SettleOn owns identity/login | Demote to an **authorization projection** (external-id/email → local role + tenant binding), JIT-provisioned from SettleOn. Drop `google_sub` + `refresh_tokens`. |
| `tenants` ([foundation.py:24](backend/models/foundation.py#L24)) | SettleOn's org/school/tenant concept | **Keep** — it is far more than an org row: it is the certification baseline (`school_type`, `certification_status`, `region`, `enrollment_count`, `eval_year`) that drives the Rule Engine. Map SettleOn's org id ↔ local `tenants.id` (e.g. add an `external_org_id`), don't replace it. |
| `students` | SettleOn may have a person/student directory | **Keep local** — these carry IEQAS-specific fields (visa, academic_status, advisor). If SettleOn has a canonical student directory, reconcile by `(tenant_id, student_no)`, but the certification data stays here. |
| `refresh_tokens`, `audit_logs` | Session store / platform audit | `refresh_tokens` becomes obsolete (SettleOn owns sessions). `audit_logs` can stay local or forward to a platform audit sink. |

**The key mapping for integration:** SettleOn org → local `tenants.id`, and SettleOn user →
local `users` row (role + tenant). Once those two mappings exist, `get_current_user` /
`get_current_tenant_id` resolve them and **the entire existing data layer works unchanged.**

---

## Key facts for integration (the direct answers)

**1. Single-tenant or multi-tenant TODAY?**
**Multi-tenant.** First-class `tenants` table; a cross-tenant operator console already onboards
universities; every domain table has `tenant_id`; every query filters by it. No single-institution
assumption exists in the data or query layer.

**2. Every hardcoded school (강서대학교) reference found:**
Only demo/seed data and cosmetic frontend strings — **none in query/business logic**:
- Backend: [seeds/demo_gangseo.py](backend/seeds/demo_gangseo.py) (+ other `demo_*.py`, `scripts/*`,
  `docs/*`) — demo data / dev tooling only.
- Frontend display strings to parametrize by tenant name:
  [dashboard/page.tsx:17](frontend/src/app/(dashboard)/dashboard/page.tsx#L17) (header subtitle);
  alert templates in
  [visa/alert](frontend/src/app/(dashboard)/dashboard/visa/alert/page.tsx#L47),
  [dropout/alert](frontend/src/app/(dashboard)/dashboard/dropout/alert/page.tsx#L21-L23),
  [tuition/alert](frontend/src/app/(dashboard)/dashboard/tuition/alert/page.tsx#L18),
  [law-education/alert](frontend/src/app/(dashboard)/dashboard/law-education/alert/page.tsx#L18),
  [lang-alert-form.tsx:40](frontend/src/components/language/lang-alert-form.tsx#L40).
- Related pin (not a school): `EVAL_YEAR = 2026` in
  [students.py:37](backend/api/routers/students.py#L37).

**3. Exact list of endpoints/queries needing a school_id added:**
Under the **recommended** approach (SettleOn identity carries the tenant → `get_current_tenant_id`
returns it): **none.** All ~20 routers already scope by the caller's tenant with **no signature
change**. Only if SettleOn instead calls as a multi-tenant service *without* per-user identity would
you add a tenant selector — and then it would touch **every** route in: `home`, `indicators`,
`illegal_stay`, `dropout`, `tuition`, `law_education`, `language`, `nationality`, `visa`, `students`,
`student_records`, `uploads`, `evidence`, `history`, `operations`, `notifications`, `tenant`, `users`,
`admin`. Recommendation: **don't**; use identity-carried tenant.

**4. What auth code must be removed to accept an external identity:**
Backend — replace the two seams in [deps.py](backend/api/deps.py) (`get_current_user`,
`get_current_tenant_id`) to verify a SettleOn token/signed header and resolve local user+tenant; then
retire [routers/auth.py](backend/api/routers/auth.py) (Google login/callback, refresh, logout),
[security.py](backend/api/security.py) (JWT/cookie helpers), the `refresh_tokens` table + rotation,
`users.google_sub`, and the `GOOGLE_*`/`JWT_SECRET`/cookie config. Frontend — retire `login/page.tsx`,
`pending/page.tsx`, `middleware.ts`, `lib/api/auth.ts`, `components/auth/*` (LogoutButton, AdminGuard),
and the `/auth/refresh`+redirect logic in `axiosInstance.ts`; hydrate `useAuthStore` from SettleOn
instead of `getMe()`; strip the `AppShell` chrome (header/sidebars/user-chip/logout).

**5. Full endpoint inventory:** see §4.2 (every method+path, what it returns, scoping). Headline:
**exactly one** tenant-facing precedent for a caller-supplied tenant id exists —
`GET /admin/tenants/{tenant_id}/users`, gated to `super_admin`. Two endpoints sit outside the tenant
model: `GET /api/v1/test/view-all` (unauthenticated debug leftover — remove) and the `/auth/*` session
endpoints (retired under SettleOn). Everything else derives tenant from the authenticated user.

---

### Bottom line
This is a **clean, low-risk integration**. The app was engineered SaaS-multi-tenant, so the feared
"single-school assumptions everywhere" problem is absent. The work is concentrated at **one identity
seam** (two functions in `deps.py` + retiring the `/auth` stack) plus **cosmetic detenanting** of a few
hardcoded 강서대학교 strings and shell-stripping on the frontend. Keep this Postgres and its
`tenants`/domain/`indicator_results` tables as-is; map SettleOn's org→`tenants.id` and
user→`users` row; and the entire dashboard, risk, and indicator engine keeps working with no query
changes.
