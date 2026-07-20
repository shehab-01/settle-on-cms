# Integration Scope — Precise Answers

> Investigation only. No code changed. Evidence = file path + line numbers + snippet for every claim.

## SUMMARY (the four one-liners)

1. **Total MOVE-bucket page count = 48** — 47 `(dashboard)/dashboard/**` pages + `admin/page.tsx` (of 51 `page.tsx` total; 2 RETIRE, 1 STRIP root redirect + 3 STRIP layouts).
2. **Does `get_current_user` get used beyond `.tenant_id`/`.role`?  → YES.** `.id` is read and **persisted** onto rows (`audit_logs.actor_user_id` in ~14 sites + `tenant_events.created_by`), and `.status` is read by `require_active`. (`.email`/`.name`/`.google_sub`/`.last_login_at` are read **only** inside the retiring `/auth` router.)
3. **Does `tenants` already have a usable stable-key column?  → NO (partial).** Only `slug` (String(50), UNIQUE) exists — usable as a fallback but semantically a human handle. There is **no** dedicated external-id column; recommend adding `settleon_key`.
4. **Any write paths stamp current-user id/email onto rows?  → YES.** `user.id` (never email/name) → `audit_logs.actor_user_id` (~14 call sites) and `tenant_events.created_by` (1). Both are real FKs to `users.id` (`ON DELETE SET NULL`).

**Net decision input:** you cannot go *pure-principal* (tenant+role only). The principal must expose a **stable `.id`** because it is written as a FK into `audit_logs` and `tenant_events`. Either keep a JIT-provisioned local `users` row, or change those two columns to store a SettleOn user key (string) and drop the FK. Everything else (all data queries) needs only `tenant_id` + the active/role gate.

---

## Q1. Frontend page inventory

**Totals:** 51 `page.tsx` + 3 `layout.tsx` = **54 route files**. Exactly **one route group** (`(dashboard)`), **two dynamic segments** (`students/[id]`, `users/[id]`). No pages-router. No google-callback page (callback is backend-side; [login/page.tsx:48](frontend/src/app/login/page.tsx#L48) just links to `${API}/auth/google/login`).

### Buckets

| Bucket | Count | Files |
|---|---:|---|
| **(a) MOVE** | **48** | 47 pages under `(dashboard)/dashboard/**` + `admin/page.tsx` |
| **(b) STRIP** | **4** | `app/page.tsx` (2-line root `redirect("/dashboard")`), `app/layout.tsx`, `app/(dashboard)/layout.tsx`, `app/admin/layout.tsx` |
| **(c) RETIRE** | **2** | `app/login/page.tsx`, `app/pending/page.tsx` |

### Full MOVE list (48) with URL

Home/cross-cutting (10): `/dashboard`, `/dashboard/calendar`, `/dashboard/indicators`, `/dashboard/upload`, `/dashboard/settings`, `/dashboard/students`, `/dashboard/students/[id]`, `/dashboard/users`, `/dashboard/users/[id]`, `/admin`.
Dropout (4): `/dashboard/dropout` `/dropout/risk` `/dropout/list` `/dropout/alert`.
Illegal-stay (4): `/dashboard/illegal-stay` `/risk` `/report` `/alert`.
Tuition (3): `/dashboard/tuition` `/list` `/alert`.
Law-education (3): `/dashboard/law-education` `/list` `/alert`.
Language (3): `/dashboard/language` `/list` `/alert`.
Visa (7): `/dashboard/visa` `/list` `/expire` `/alert` `/appointment` `/change` `/extension`.
Nationality (4): `/dashboard/nationality` `/list` `/analysis` `/alert`.
Operations (6): `/dashboard/operations` `/notice` `/counsel` `/complaint` `/audit` `/alertlog`.
History (4): `/dashboard/history` `/request` `/docs` `/action`.

> Caveat on `/admin`: bucketed MOVE (console body), but its wrapper `admin/layout.tsx` is STRIP and it depends on `components/auth/admin-guard` + `logout-button` (RETIRE-adjacent). Re-gate it via SettleOn's operator role.

### MOVE integration weight

**~40 of 48 pages are thin** — a `"use client"` shell that renders `<PageHeader>` + one feature component + a `useEffect` fetch. Weight lives in shared components, not pages. Examples:
- Lightest: `*/list` pages are ~15 lines (`tuition/list/page.tsx:1-15` = `<PageHeader>` + `<TuitionListTable>`); `nationality/analysis/page.tsx:1-32` = fetch + `<SimpleTable>`.
- Heaviest inline logic: `indicators/page.tsx:1-151` (fetch + local meter math), still no charts/tables.
- Chart pages delegate: `dropout/page.tsx:1-40` pulls the shared `indicator-dashboard` hooks + `TrendChartOrEmpty` (→ recharts) — no inline chart code.

**Shared-component clusters (so you carry the set, not the page count):**
- 6 `*/alert` pages → all share `AlertSendForm`.
- 5 indicator pages (dropout, tuition, law-education, language, illegal-stay) → share `indicator-dashboard` (`useCertificationSummary`/`useIndicatorTrends` + `IndicatorBadge`/`IndicatorKpis`) + `trend-chart` + evidence modal.
- every `*/list` / `*/risk` page → a per-domain table wrapping `DataTable`/`SimpleTable`.
- every page → `PageHeader`.

### Shared component/hook footprint of the MOVE set

**~55–60 distinct shared modules**: `components/common/` (30), `components/ui/` (27 shadcn), 10 domain component folders, plus `stores/` (2), `config/navigation.ts`, `lib/api/` (17), `data/` (16 mock adapters), `hooks/use-mobile.ts`.

Top by usage breadth:

| Component | Path | Files using |
|---|---|---:|
| `PageHeader` | components/common/page-header.tsx | 47 |
| `Pill` | components/common/pill.tsx | 45 |
| `SectionCard` | components/common/section-card.tsx | 26 |
| `SimpleTable` | components/common/simple-table.tsx | 26 |
| `DataTable` | components/common/data-table.tsx | 12 |
| `AlertSendForm` | components/common/alert-send-form.tsx | 6 |
| `indicator-dashboard` | components/common/indicator-dashboard.tsx | 5 |
| `TrendChartOrEmpty` | components/common/trend-chart.tsx | 3 |

**Heavy deps (package.json):** `recharts ^3.8.0`, `radix-ui`+`shadcn`, `zustand ^5`, `axios ^1.13`, cva/clsx/tailwind-merge, `lucide-react`. **Absent:** `@tanstack/table`, any date library (tables + calendar are hand-rolled).
- **Charts funnel through ONE file:** `components/common/charts.tsx` (`LineChartMini`/`BarChartMini`) — the only recharts wrapper pages consume.
- **Student profile drawer + risk modal** (`components/student/*`) are **not imported by any page**; they're mounted globally in `AppShell` ([app-shell.tsx:18-19,109-110](frontend/src/components/layout/app-shell.tsx#L18-L19)) and opened via `stores/ui-store.ts`. Keeping them means carrying `AppShell` + `ui-store` + `charts.tsx`.
- **No date picker** anywhere; `components/calendar/calendar-board.tsx` is custom, no date-lib.

---

## Q2. `get_current_user` return shape

### The two dependencies ([backend/api/deps.py](backend/api/deps.py))

```python
# deps.py:21-45
async def get_current_user(request: Request, session: AsyncSession = Depends(get_db)) -> User:
    token = request.cookies.get(config.ACCESS_COOKIE_NAME)
    if not token: raise HTTPException(401, "not authenticated")
    payload = decode_token(token)                       # jwt verify
    if payload.get("typ") != "access": raise HTTPException(401, "invalid token type")
    user_id = uuid.UUID(payload["sub"])
    user = await session.get(User, user_id)             # ORM row
    if user is None: raise HTTPException(401, "user not found")
    return user

# deps.py:48-51
async def require_active(user: User = Depends(get_current_user)) -> User:
    if user.status != "active": raise HTTPException(403, "account is not active")
    return user

# deps.py:54-60
async def get_current_tenant_id(user: User = Depends(require_active)):
    if user.tenant_id is None: raise HTTPException(403, "operator accounts have no tenant scope; ...")
    return user.tenant_id
```

The principal is the **`User` ORM model** ([backend/models/foundation.py:67-95](backend/models/foundation.py#L67-L95)).

### Every attribute defined on `User`

| Attribute | Type | Source |
|---|---|---|
| `id` | UUID (PK) | foundation.py:70-72 |
| `tenant_id` | UUID \| None (FK→tenants, ondelete RESTRICT) | foundation.py:73-75 |
| `email` | str (unique) | foundation.py:76 |
| `name` | str \| None | foundation.py:77 |
| `role` | str (`super_admin`\|`admin`\|`international_office_member`) | foundation.py:78 |
| `status` | str (`pending`\|`active`\|`inactive`) | foundation.py:79-81 |
| `google_sub` | str \| None (unique) | foundation.py:83 |
| `last_login_at` | datetime \| None | foundation.py:84 |
| `created_at`, `updated_at` | datetime (TimestampMixin) | mixins |

### All usages of the current-user principal, and which attribute is read

The `User` object is injected as `user: User = Depends(require_active)` (or `get_current_user`). Reads found (grep `\buser\.<attr>\b` across `backend/`, excluding alembic):

**Inside `deps.py` / gates (always active):**
- `.status` — `require_active` gate ([deps.py:49](backend/api/deps.py#L49)).
- `.tenant_id` — `get_current_tenant_id` ([deps.py:55,60](backend/api/deps.py#L55)).
- `.role` — `require_operator` gate ([operator.py:40](backend/api/routers/operator.py#L40)).

**Write-stamping `user.id` onto rows (the important set — see Q's write-path list below):**
- `admin.py:32`, `indicators.py:293`, `evidence.py:157`, `operations.py:153`, `students.py:570`, `students.py:594`, `visa.py:275`, `visa.py:311`, `visa.py:336`, `visa.py:513`, `tenant.py:155`, `uploads.py:139`, `student_records.py:142`, `student_records.py:151`, `home.py:176`.

**Only inside the RETIRING `/auth` router** ([auth.py](backend/api/routers/auth.py)):
- `.email` (:178), `.name` (:177), `.google_sub` (:147-148, set on login), `.last_login_at` (:149, set on login), plus `.id`/`.role`/`.status`/`.tenant_id` for session issue + `/auth/me` (:62,69-71,144,153,155,171-181,218).

**Gate-only usages (inject `user` to require active, read NO attribute):** the `history` POST handlers ([history.py:86,155](backend/api/routers/history.py#L86)) and the `operations` complaint create ([operations.py:308](backend/api/routers/operations.py#L308)) — they enforce active-ness but never touch a user field.

### Explicit answer: is any attribute other than `.tenant_id`/`.role` read?

**YES — two:**
- **`.id`** — read in **15 sites** and *persisted* as a FK (`actor_user_id` / `created_by`). This is the one that blocks a pure principal.
- **`.status`** — read by `require_active` (the active-account gate).

`.email`, `.name`, `.google_sub`, `.last_login_at` are **never** read outside the retiring `/auth` router → after auth removal, the non-auth backend reads only `.id`, `.role`, `.status`, `.tenant_id` from the principal.

### Every write path stamping a current-user id/email onto a row

**Email/name: NONE.** Only `user.id` (UUID) is ever stamped. Two destination columns:

**A. `tenant_events.created_by = user.id`** (INSERT) — [home.py:176](backend/api/routers/home.py#L176) `create_event`.
Column: [operations.py:191-193](backend/models/operations.py#L191-L193) `created_by → users.id ON DELETE SET NULL`.

**B. `audit_logs.actor_user_id = user.id`** (INSERT) — ~14 sites, direct or via services:
- Direct: [students.py:570](backend/api/routers/students.py#L570) (STUDENT_CREATE), [students.py:594](backend/api/routers/students.py#L594) (STUDENT_UPDATE), [visa.py:275,311,336,513](backend/api/routers/visa.py#L275), [indicators.py:293](backend/api/routers/indicators.py#L293) (HISTORY_IMPORT), [evidence.py:157](backend/api/routers/evidence.py#L157), [operations.py:153](backend/api/routers/operations.py#L153) (COUNSEL_CREATE), [student_records.py:151](backend/api/routers/student_records.py#L151).
- Via `actor_user_id=` passed into recalc/upload services which then write `AuditLog`: [admin.py:32](backend/api/routers/admin.py#L32), [tenant.py:155](backend/api/routers/tenant.py#L155), [uploads.py:139](backend/api/routers/uploads.py#L139), [student_records.py:142](backend/api/routers/student_records.py#L142) → [services/recalc.py](backend/api/services/recalc.py), [services/upload.py:424](backend/api/services/upload.py#L424), [services/summary.py:99-109](backend/api/services/summary.py#L99-L109).
Column: [foundation.py:107-109](backend/models/foundation.py#L107-L109) `actor_user_id → users.id ON DELETE SET NULL`.

> Not user-derived (don't be misled): `upload_batches.uploader` is a client `Form` field defaulting to a constant ([uploads.py:111](backend/api/routers/uploads.py#L111)), and `counseling_records.counselor` is a request-body field ([operations.py:145](backend/api/routers/operations.py#L145)) — neither reads the principal.

---

## Q3. `tenants` table + mapping key

### Schema ([backend/models/foundation.py:24-64](backend/models/foundation.py#L24-L64))

```python
class Tenant(Base, TimestampMixin):
    __tablename__ = "tenants"
    id:                       UUID  PK, server_default gen_random_uuid()
    slug:                     String(50)  UNIQUE, NOT NULL
    name:                     String(200) NOT NULL
    school_type:              String(20)  NOT NULL   # 4YEAR|COLLEGE|GRAD_SCHOOL
    certification_status:     String(20)  NOT NULL   # CERTIFIED|NOT_CERTIFIED
    region:                   String(20)  NOT NULL   # METRO|NON_METRO
    enrollment_count:         Integer     NOT NULL
    domestic_avg_net_tuition: Numeric(12,2) NULL
    new_student_count:        Integer     NULL
    eval_year:                Integer     NULL
```

**Unique constraints:** `slug` (column-level `unique=True`) is the only uniqueness besides the PK. **Check constraints:** `school_type`, `certification_status`, `region`, `enrollment_count >= 0`, `new_student_count >= 0`. **No external-id / code / settleon_key column exists.**

### Stable-key answer

**No dedicated key column.** The only candidate today is **`slug`** (unique, e.g. `"gangseo"` — [demo_gangseo.py:37](backend/seeds/demo_gangseo.py#L37)), but it is a human-readable handle set at onboarding ([operator.py:59](backend/api/routers/operator.py#L59), pattern `^[a-z0-9-]+$`), not an opaque platform id. **Recommendation:** add a nullable-unique `settleon_key` (or `external_org_id`) column and map SettleOn org → `tenants.id` through it, rather than overloading `slug`. (One Alembic revision; no data-model ripple since everything already keys on `tenants.id`.)

### PK type + how `get_current_tenant_id` returns it

PK is **UUID**. `get_current_tenant_id` returns `user.tenant_id` — a **UUID** (or raises 403 if NULL) — [deps.py:54-60](backend/api/deps.py#L54-L60). Every downstream query compares `<Table>.tenant_id == tenant_id` against that UUID.

---

## Q4. Auth removal surface

### Files/tables to remove when retiring local auth (confirmed)

| Item | Location | Note |
|---|---|---|
| Auth router | [backend/api/routers/auth.py](backend/api/routers/auth.py) (whole file) | Google login/callback, `/auth/refresh`, `/auth/logout`, `/auth/me` |
| JWT + cookie helpers | [backend/api/security.py](backend/api/security.py) (whole file) | `encode_access/refresh/state`, `decode_token`, cookie set/clear |
| `refresh_tokens` table | model [foundation.py:120-142](backend/models/foundation.py#L120-L142); created in migration [0017_user_google_auth.py:26-38](backend/alembic/versions/0017_user_google_auth.py#L26-L38) | rotation/reuse store — obsolete |
| `users.google_sub` (+ `ix_users_google_sub`) | model [foundation.py:83](backend/models/foundation.py#L83); migration [0017:21-24](backend/alembic/versions/0017_user_google_auth.py#L21-L24) | invite/binding field |
| OAuth/JWT config | [config.py:29-56](backend/config.py#L29-L56) + `.env` (`GOOGLE_*`, `JWT_SECRET`, cookie flags) | replaced by SettleOn key/issuer config |

### `GET /api/v1/test/view-all` — exists and unauthenticated? → **YES**

[backend/api/routers/test_router.py:7-11](backend/api/routers/test_router.py#L7-L11): `router = APIRouter(prefix="/api/v1/test")`; `@router.get("/view-all")`; `async def view_all_agents():` — **no `Depends`, no auth, no tenant.** Debug leftover; remove.

### What BREAKS if the `/auth` stack is removed

**Backend imports/registration:**
- [main.py:24](backend/main.py#L24) `from api.routers.auth import router as auth_router` and [main.py:85](backend/main.py#L85) `app.include_router(auth_router)` — **remove both lines** or the app won't import.
- [deps.py:16](backend/api/deps.py#L16) `from api.security import decode_token`, used at [deps.py:33](backend/api/deps.py#L33) — **breaks if `security.py` is deleted.** (Expected: `get_current_user` is being rewritten to verify a SettleOn token instead of `decode_token`.)
- [models/__init__.py:19,44](backend/models/__init__.py#L19) import + `__all__` list `RefreshToken` — **remove** if the model is dropped, else metadata import fails.
- **`refresh_tokens` readers:** only [auth.py](backend/api/routers/auth.py) (`_issue_session`, `/refresh`, `/logout` at :61,203,209,236). **No other module reads it** — clean to drop.

**Frontend callers of `/auth/*` (must be rewired/removed):**
- [login/page.tsx:48](frontend/src/app/login/page.tsx#L48) → `${API}/auth/google/login` (RETIRE page).
- [lib/axiosInstance.ts:63](frontend/src/lib/axiosInstance.ts#L63) `POST /auth/refresh` + noRetry list [:35-37](frontend/src/lib/axiosInstance.ts#L35-L37) (`/auth/refresh|logout|google`).
- [lib/api/auth.ts:16](frontend/src/lib/api/auth.ts#L16) `GET /auth/me`, [:20](frontend/src/lib/api/auth.ts#L20) `POST /auth/logout`.
- [stores/auth-store.ts:7](frontend/src/stores/auth-store.ts#L7) hydrated from `/auth/me` — repoint to SettleOn identity.
- `LogoutButton` usages: [app-header.tsx:8](frontend/src/components/layout/app-header.tsx#L8), [admin/layout.tsx:2](frontend/src/app/admin/layout.tsx#L2), [pending/page.tsx:6](frontend/src/app/pending/page.tsx#L6).

**Not affected:** every data router derives tenant from `get_current_tenant_id`; none imports `auth.py` or `security.py` directly (only `deps.py` does). So once `deps.py` is repointed at SettleOn and `main.py`/`models/__init__.py` lose the two references, nothing else in the data layer breaks.
