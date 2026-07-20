# Phase 2 Teardown Checklist — remove CMS's own Google/session auth

**Investigation only. No code was changed.** Current-state map so nothing the IEQAS
path depends on breaks. After teardown, identity comes ONLY from the IEQAS token
(verified in `backend/api/ieqas_auth.py`, consumed in `backend/api/deps.py`).

## SUMMARY (one line each)

1. **Fallback lines:** remove [deps.py:142-159](backend/api/deps.py#L142-L159) and **replace with a single `raise HTTPException(status_code=401, detail="not authenticated")`** (do not just delete — the function would otherwise fall through and return `None`). Drop imports `uuid` (L20), `jwt` (L22), `from api.security import decode_token` (L29). **Keep** `config` (IEQAS branch uses `config.IEQAS_COOKIE_NAME`), `select`, `AsyncSession`, `Depends/HTTPException/Request`, `get_db`, `Tenant/User`, `api.ieqas_auth`.
2. **auth.py:** NOT fully deletable as-is. 5 of 6 endpoints go, but **`GET /auth/me` is the frontend's identity/hydration endpoint and must be re-homed first** (see §2). Unregistered by removing [main.py:24](backend/main.py#L24) + [main.py:85](backend/main.py#L85).
3. **security.py:** fully deletable **after** auth.py is gone AND deps.py fallback removed. Only importers are auth.py + deps.py — both cease to import it. Zero remaining importers.
4. **refresh_tokens drop migration:** drafted below as **0025 → 0024**. `RefreshToken` model + `models/__init__.py` entries removed. **`google_sub` KEPT** — the IEQAS JIT-upsert reads AND writes it. Earlier "drop google_sub" advice is OVERRIDDEN.
5. **Frontend `/auth/*` callers: 4 distinct endpoints, 8 call sites.** `/auth/me` (repoint/re-home — still needed), `/auth/logout` (repoint to SettleOn return), `/auth/refresh` (remove), `/auth/google/login` (remove with login page). Plus `middleware.ts` gates on the wrong cookie and 5 sites redirect to the retiring `/login` (§4).
6. **Host rebuild target confirmed:** `NEXT_PUBLIC_API_URL=https://certification.settle-on.com/api`. The `/api` suffix is **correct** — Caddy `handle_path /api/*` strips it, axios `baseURL` carries `/api`, call sites add only `/auth/...` etc. (no double `/api`).
7. **IEQAS-path breakage risk if guard-rail list removed: ZERO** — provided §6 is respected.

---

## 1. THE FALLBACK REMOVAL (deps.py)

### Current `get_current_user` — [deps.py:118-159](backend/api/deps.py#L118-L159)

The IEQAS branch to **KEEP** ([deps.py:130-140](backend/api/deps.py#L130-L140)):

```python
    # --- IEQAS external-token path -----------------------------------------
    ieqas_cookie = request.cookies.get(config.IEQAS_COOKIE_NAME)
    if ieqas_cookie:
        try:
            claims = verify_ieqas_token(ieqas_cookie)
            return await _user_from_ieqas(session, claims)
        except IeqasTokenError as exc:
            raise HTTPException(status_code=401, detail=str(exc))
```

The legacy fallback to **REMOVE** — exactly [deps.py:142-159](backend/api/deps.py#L142-L159):

```python
    # --- legacy Google/access-cookie path (Phase-2 removal) ----------------
    token = request.cookies.get(config.ACCESS_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="not authenticated")
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="invalid or expired session")
    if payload.get("typ") != "access":
        raise HTTPException(status_code=401, detail="invalid token type")
    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(status_code=401, detail="invalid token")
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="user not found")
    return user
```

> ⚠️ **Do not delete lines 142-159 bare.** When the IEQAS cookie is absent, control
> currently *falls into* this block. Replace the whole block with one terminal raise:
> ```python
>     # No IEQAS cookie present -> not authenticated.
>     raise HTTPException(status_code=401, detail="not authenticated")
> ```
> Cosmetic (optional): the transition notes in the module docstring
> [deps.py:8-17](backend/api/deps.py#L8-L17) and the `get_current_user` docstring
> [deps.py:122-129](backend/api/deps.py#L122-L129) still describe the fallback.

### Imports after removal — [deps.py:20-31](backend/api/deps.py#L20-L31)

| Import | Line | Verdict |
|---|---|---|
| `import uuid` | 20 | **DROP** — only `uuid.UUID(payload["sub"])` in the fallback used it |
| `import jwt` | 22 | **DROP** — only `except jwt.PyJWTError` in the fallback used it |
| `import config` | 27 | **KEEP** — IEQAS branch uses `config.IEQAS_COOKIE_NAME` (L131) |
| `from api.ieqas_auth import IeqasTokenError, map_role, verify_ieqas_token` | 28 | **KEEP** — IEQAS path |
| `from api.security import decode_token` | 29 | **DROP** — only the fallback used it |
| `from fastapi import Depends, HTTPException, Request` | 23 | **KEEP** — all three used by IEQAS path / require_active |
| `from sqlalchemy import select` | 24 | **KEEP** — `_resolve_tenant_by_key`, `_user_from_ieqas` |
| `from sqlalchemy.ext.asyncio import AsyncSession` | 25 | **KEEP** |
| `from database import get_db` | 30 | **KEEP** |
| `from models.foundation import Tenant, User` | 31 | **KEEP** — both used by IEQAS path |

Net: drop **3** imports (`uuid`, `jwt`, `decode_token`). `config.ACCESS_COOKIE_NAME`
usage disappears with the fallback, but `config` itself stays.

---

## 2. AUTH ROUTER + SECURITY MODULE

### `backend/api/routers/auth.py` — every endpoint

| Endpoint | Lines | Phase-2 disposition |
|---|---|---|
| `GET /auth/google/login` | [78-92](backend/api/routers/auth.py#L78-L92) | DELETE (Google OAuth kickoff) |
| `GET /auth/google/callback` | [95-161](backend/api/routers/auth.py#L95-L161) | DELETE (code exchange, issues cookies) |
| **`GET /auth/me`** | [165-183](backend/api/routers/auth.py#L165-L183) | **⚠️ RE-HOME — the frontend hydrates from this (app-shell, admin-guard, pending). It uses `Depends(get_current_user)`, so it works under IEQAS as-is; it just cannot live in a deleted file.** |
| `POST /auth/refresh` | [186-225](backend/api/routers/auth.py#L186-L225) | DELETE (refresh rotation — IEQAS has no refresh) |
| `POST /auth/logout` | [228-244](backend/api/routers/auth.py#L228-L244) | DELETE (revokes refresh jti) |
| Helpers `_now/_frontend/_login_error/_issue_session` | [45-74](backend/api/routers/auth.py#L45-L74) | DELETE with the file |

**Can the WHOLE file be deleted? Not until `/auth/me` is relocated.** Everything
except `/me` is Google/refresh machinery and can go. `/me` is the only route the
merged frontend still depends on for user identity (role/status/tenant_name for the
UI). Two options:
- **(a)** Keep a minimal `auth.py` router exposing only `/auth/me` (drop all Google/refresh/logout code + the `api.security`, `RefreshToken`, `httpx`, `secrets` imports). Then security.py + refresh_tokens can still be deleted.
- **(b)** Move the `/me` handler into a surviving router (e.g. `users` or a new `session` router) and delete `auth.py` entirely; update the frontend base path if it changes.

If you pick (b) and the path changes from `/auth/me`, update `getMe()` in
[lib/api/auth.ts:15-17](frontend/src/lib/api/auth.ts#L15-L17) accordingly.

### Unregistering auth.py — [backend/main.py](backend/main.py)

Remove exactly:
- [main.py:24](backend/main.py#L24) — `from api.routers.auth import router as auth_router`
- [main.py:85](backend/main.py#L85) — `app.include_router(auth_router)`

(Only place auth_router is imported/registered — confirmed by grep.) If you take
option (a)/(b) above, keep an include for whichever router now serves `/me`.

### `backend/api/security.py`

Importers, confirmed by grep across `backend/`:
- `backend/api/routers/auth.py` — [L31-38](backend/api/routers/auth.py#L31-L38) (`clear_auth_cookies, decode_token, encode_access, encode_refresh, encode_state, set_auth_cookies`)
- `backend/api/deps.py` — [L29](backend/api/deps.py#L29) (`decode_token`) — removed in §1

**No other module imports `api.security`.** After auth.py is deleted (or reduced to
just `/me`, which uses `get_current_user`, not security) and the deps.py fallback is
gone, **security.py has zero importers and the whole file can be deleted.** Nothing
must survive from it.

---

## 3. DATABASE OBJECTS TO DROP

### refresh_tokens — used ONLY by the deleted auth.py

- Model `RefreshToken` — [models/foundation.py:121-143](backend/models/foundation.py#L121-L143). Referenced only in `auth.py` (`_issue_session`, `/refresh`, `/logout`). Delete the class.
- `models/__init__.py` — remove from the import [__init__.py:19](backend/models/__init__.py#L19) (`from models.foundation import AuditLog, RefreshToken, Tenant, User` → drop `RefreshToken`) and from `__all__` [__init__.py:44](backend/models/__init__.py#L44) (`"RefreshToken",`).

### users.google_sub — **KEEP (Phase-1 override)**

The IEQAS JIT-upsert **reads and writes** `google_sub` (it stores the SettleOn `sub`):
- Read/query: [deps.py:85](backend/api/deps.py#L85) `select(User).where(User.google_sub == settleon_sub)`
- Write on create: [deps.py:102](backend/api/deps.py#L102) `google_sub=settleon_sub`
- Write on update: [deps.py:112](backend/api/deps.py#L112) `user.google_sub = settleon_sub`
- Column def: [foundation.py:84](backend/models/foundation.py#L84); unique index `ix_users_google_sub` from [0017:24](backend/alembic/versions/0017_user_google_auth.py#L24).

**Confirmed: `google_sub` stays. Do NOT drop the column or `ix_users_google_sub`.**
The earlier "drop google_sub" guidance is superseded by Phase 1 — it is now the
IEQAS identity key.

### Alembic migration 0025 (drops refresh_tokens only)

Raw-SQL style matching [0017](backend/alembic/versions/0017_user_google_auth.py) /
[0024](backend/alembic/versions/0024_tenant_settleon_key.py). Downgrade re-creates the
table verbatim from 0017's upgrade. **`google_sub` is untouched.**

```python
"""drop refresh_tokens (Phase 2 — CMS Google/session auth removed).

The refresh_tokens table backed the CMS's own refresh-token rotation, used only by
the deleted routers/auth.py. Identity now comes solely from the IEQAS external token
(stateless, no server-side refresh). users.google_sub is DELIBERATELY LEFT INTACT —
it stores the SettleOn sub for the IEQAS JIT-upsert.

Revision ID: 0025
Revises: 0024
Create Date: (Phase 2 — SettleOn/CMS merge)
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS refresh_tokens;")


def downgrade() -> None:
    op.execute(
        """
        CREATE TABLE refresh_tokens (
            id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            jti        UUID NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )
    op.execute("CREATE INDEX ix_refresh_tokens_user ON refresh_tokens (user_id);")
```

> Note: `DROP TABLE refresh_tokens` also drops its `ix_refresh_tokens_user` index and
> the `jti` unique constraint automatically — no separate DROP INDEX needed.

---

## 4. FRONTEND TEARDOWN

### Pages to retire

- **`frontend/src/app/login/page.tsx`** — Google login page. Sole link is its own `${API}/auth/google/login` button ([login/page.tsx:48](frontend/src/app/login/page.tsx#L48)).
- **`frontend/src/app/pending/page.tsx`** — "awaiting approval" page. IEQAS arrivals are pre-authenticated (`status="active"`, [deps.py:99](backend/api/deps.py#L99)/[110](backend/api/deps.py#L110)), so no user is ever `pending` on this path.

**What redirects INTO `/login` (will be dead after retiring the page) — must be
repointed, not just left:**
| Site | Line | Currently |
|---|---|---|
| `middleware.ts` | [11-19](frontend/src/middleware.ts#L11-L19) | redirects to `/login` when the **`refresh_token`** cookie is absent |
| `axiosInstance.ts` | [74](frontend/src/lib/axiosInstance.ts#L74) | `window.location.href = "/login"` on refresh failure |
| `logout-button.tsx` | [27](frontend/src/components/auth/logout-button.tsx#L27) | `window.location.href = "/login"` after logout |
| `admin-guard.tsx` | [36](frontend/src/components/auth/admin-guard.tsx#L36) | `.catch(() => router.replace("/login"))` |
| `app-shell.tsx` | [51](frontend/src/components/layout/app-shell.tsx#L51) | `.catch(() => router.replace("/login"))` |

**What redirects INTO `/pending`:** `app-shell.tsx` [33-36](frontend/src/components/layout/app-shell.tsx#L33-L36) (`if (me.status !== "active") router.replace("/pending")`). Becomes dead once every IEQAS user is active.

> ⚠️ **`middleware.ts` is a live breakage.** It gates `/dashboard` + `/admin` on the
> presence of cookie **`refresh_token`** ([middleware.ts:11](frontend/src/middleware.ts#L11)),
> which Phase 2 stops issuing. The IEQAS cookie is `ieqas_token` (`IEQAS_COOKIE_NAME`).
> Left unchanged, middleware bounces *every* authenticated IEQAS user to the (retired)
> `/login`. It must be updated to check `ieqas_token` — or removed and the gate left to
> `get_current_user` + the axios 401 handler. In the merged world these `/login`
> redirects should instead send the user back to SettleOn to re-auth.

### LogoutButton — every usage

`frontend/src/components/auth/logout-button.tsx` calls `logout()` (→ `POST /auth/logout`,
404 after teardown) then `window.location.href = "/login"`.

| Usage | Line | Recommended replacement |
|---|---|---|
| `app-header.tsx` | import [8](frontend/src/components/layout/app-header.tsx#L8), render [69](frontend/src/components/layout/app-header.tsx#L69) | **Repoint** "logout" to *return to SettleOn* (leave the cert module). Drop the `/auth/logout` call; the real session lives in the parent SettleOn app. |
| `admin/layout.tsx` | import [2](frontend/src/app/admin/layout.tsx#L2), render [17](frontend/src/app/admin/layout.tsx#L17) | Same — repoint to SettleOn return. |
| `pending/page.tsx` | import [6](frontend/src/app/pending/page.tsx#L6), render [31](frontend/src/app/pending/page.tsx#L31) | **Removed** with the page. |

Simplest: change `LogoutButton.onClick` to drop `await logout()` and navigate to the
SettleOn host (or a configured return URL) instead of `/login`. Keeping it as a local
"logout" that hits `/auth/logout` will 404.

### Every frontend call to `/auth/*` (will 404 after backend teardown)

| Endpoint | Call site(s) | Becomes |
|---|---|---|
| `GET /auth/me` | `getMe()` [lib/api/auth.ts:15-17](frontend/src/lib/api/auth.ts#L15-L17); called by app-shell [31](frontend/src/components/layout/app-shell.tsx#L31), admin-guard [19](frontend/src/components/auth/admin-guard.tsx#L19), pending [12](frontend/src/app/pending/page.tsx#L12) | **REPOINT** — still needed. Keep `/auth/me` (option a) or update `getMe()` to the re-homed path (option b). |
| `POST /auth/logout` | `logout()` [lib/api/auth.ts:19-21](frontend/src/lib/api/auth.ts#L19-L21); LogoutButton [22](frontend/src/components/auth/logout-button.tsx#L22) | **REMOVE** the call; repoint the button to SettleOn. |
| `POST /auth/refresh` | axios 401 interceptor [axiosInstance.ts:63](frontend/src/lib/axiosInstance.ts#L63); `noRetry()` guard [35](frontend/src/lib/axiosInstance.ts#L35) | **REMOVE** the refresh-and-replay logic. IEQAS token has no client-side refresh; on 401 send the user back to SettleOn. |
| `GET /auth/google/login` | login page button [login/page.tsx:48](frontend/src/app/login/page.tsx#L48) | **REMOVE** with the login page. |

Also the `noRetry()` allow-list [axiosInstance.ts:32-39](frontend/src/lib/axiosInstance.ts#L32-L39)
names `/auth/refresh`, `/auth/logout`, `/auth/google` — all removed with the refresh logic.

`stores/auth-store.ts` needs **no change** — it's a plain zustand store hydrated by
whatever calls `getMe()`; `hydrate/clear/setRole` stay. It has no direct `/auth/*` call.

### admin/page.tsx (operator console) — flag only, do NOT redesign

`frontend/src/app/admin/page.tsx` renders under `admin/layout.tsx`, which wraps it in
`AdminGuard` + `LogoutButton`. It needs:
- **AdminGuard** ([admin-guard.tsx](frontend/src/components/auth/admin-guard.tsx)) to keep resolving identity — it calls `getMe()` and checks `me.role === "super_admin"`. So it depends on `/auth/me` surviving (see repoint above) and on the role coming through IEQAS. **Note:** the IEQAS role map ([ieqas_auth.py:94-97](backend/api/ieqas_auth.py#L94-L97)) does **not** map any SettleOn role to CMS `super_admin`, so no IEQAS user currently passes AdminGuard — operator access must be granted deliberately (as the module comment says). Flag for the operator-console owner; not part of auth teardown.
- **LogoutButton** in its layout — repoint per the table above.

The page itself calls only `/lib/api/operator` endpoints (getTenants/createTenant/
getTenantUsers) — none are `/auth/*`, so it is otherwise unaffected.

---

## 5. FRONTEND HOST REBUILD

### NEXT_PUBLIC_API_URL consumers (confirmed by grep, excl. build cache)

Exactly two:
- [frontend/src/app/login/page.tsx:5](frontend/src/app/login/page.tsx#L5) — `const API = process.env.NEXT_PUBLIC_API_URL;` (retired with the login page)
- [frontend/src/lib/axiosInstance.ts:15](frontend/src/lib/axiosInstance.ts#L15) — `baseURL: process.env.NEXT_PUBLIC_API_URL`

**After `login/page.tsx` is retired, `axiosInstance.ts` is the only remaining consumer.** ✅

### Build arg for the prod image

```
NEXT_PUBLIC_API_URL=https://certification.settle-on.com/api
```

It is a **build arg**, inlined at `npm run build` — see
[frontend/Dockerfile:11-14](frontend/Dockerfile#L11-L14) (`ARG NEXT_PUBLIC_API_URL` /
`ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL`). Not settable at runtime.

### Is the `/api` suffix correct? **Yes.**

Request-URL construction, end to end:
1. axios `baseURL = NEXT_PUBLIC_API_URL` (= `.../api`), and **call sites add only the
   route** — e.g. `axiosInstance.get("/auth/me")`, `.post("/auth/refresh")`, `getTenants` →
   `/operator/...`. No call site prepends `/api`. So the browser requests
   `https://certification.settle-on.com/api/auth/me`.
2. Caddy `handle_path /api/*` **strips** the `/api` prefix and reverse-proxies to
   `backend:3030` — [Caddyfile:9-11](Caddyfile#L9-L11) (comment: `/api/auth/google/callback -> /auth/google/callback`).
3. Backend receives `/auth/me` — its real route.

So the frontend must call `.../api/...` and the `/api` belongs **in the baseURL**, exactly
as stated. The dev value `http://localhost:3030` has **no** `/api` (no Caddy in dev; axios
talks to the backend directly), which is why the suffix lives in the env var, not the code.

> Deployment note (not asked, flagged): the prod stack
> ([docker-compose.prod.yml](docker-compose.prod.yml)) drives Caddy off `SITE_ADDRESS`
> (a nip.io host). Serving `certification.settle-on.com` means pointing `SITE_ADDRESS`
> (or the Caddyfile site block) at that hostname, plus setting `GOOGLE_REDIRECT_URI`/
> `FRONTEND_URL`/`COOKIE_DOMAIN` for the real domain. Backend env still lists the Google
> vars — harmless once the router is gone, but they can be dropped from
> [docker-compose.prod.yml:48-50](docker-compose.prod.yml#L48-L50) too.

---

## 6. MUST NOT BE TOUCHED (guard rail — removing any of these breaks IEQAS)

| Item | Location | Why it stays |
|---|---|---|
| `api/ieqas_auth.py` (entire file) | [backend/api/ieqas_auth.py](backend/api/ieqas_auth.py) | Token verification + role map — the whole IEQAS trust boundary |
| IEQAS branch in `get_current_user` | [deps.py:130-140](backend/api/deps.py#L130-L140) | The surviving auth path |
| `_resolve_tenant_by_key` | [deps.py:34-63](backend/api/deps.py#L34-L63) | Maps `tkey` → local tenant (lazy-provisions) |
| `_user_from_ieqas` | [deps.py:66-115](backend/api/deps.py#L66-L115) | JIT-upserts the local user |
| `require_active` / `get_current_tenant_id` | [deps.py:162-174](backend/api/deps.py#L162-L174) | Downstream of get_current_user; ~18 routers depend on them |
| `Tenant.settleon_key` | [foundation.py:35](backend/models/foundation.py#L35) + migration [0024](backend/alembic/versions/0024_tenant_settleon_key.py) | Resolution key for `tkey` |
| `users.google_sub` (col + `ix_users_google_sub`) | [foundation.py:84](backend/models/foundation.py#L84), [0017:21-24](backend/alembic/versions/0017_user_google_auth.py#L21-L24) | Stores the SettleOn `sub`; IEQAS identity key |
| `config.IEQAS_*` vars | [config.py:57-61](backend/config.py#L57-L61) (`IEQAS_TOKEN_SECRET/ISSUER/AUDIENCE`, `IEQAS_COOKIE_NAME`) | Consumed by ieqas_auth.py + deps.py |
| `config` import in deps.py | [deps.py:27](backend/api/deps.py#L27) | Still needed for `IEQAS_COOKIE_NAME` |

**Breakage risk to the IEQAS path if the above is respected: ZERO.**

The one caveat that is *not* an IEQAS dependency but IS a frontend dependency: **`GET
/auth/me` must be re-homed before `auth.py` is deleted** (§2 / §4), otherwise the CMS
frontend loses user hydration even though backend IEQAS auth still works.
