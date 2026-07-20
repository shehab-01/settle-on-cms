# Integration Phase 1 — Auth Precheck (investigation only, no code changed)

Facts confirmed against the actual code before adding a token-based (SettleOn/IEQAS)
auth path alongside the existing Google-cookie auth. Secret **values** redacted;
variable names + structure shown.

---

## 1. config.py structure

**Two different modules named `config` exist — do not confuse them:**

| Module | Import path | Purpose |
|---|---|---|
| [backend/config.py](backend/config.py) | `import config` | App/auth/OAuth/cookie config (this is the auth one) |
| [backend/api/config.py](backend/api/config.py) | `from api.config import ...` | Evaluation-year defaults only (`DEFAULT_EVAL_YEAR`, `tenant_eval_year`) |

### Loading pattern — plain `os.getenv`, NOT pydantic

[backend/config.py:1-26](backend/config.py#L1-L26) — a plain module of module-level
constants. Loading is `python-dotenv` `load_dotenv()` at import + `os.getenv` per value.
No `BaseSettings`/`Settings` class.

```python
import os
from dotenv import load_dotenv
load_dotenv()  # loads backend/.env; does NOT override vars already in OS env (compose wins)

def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}
```

### Exact definitions requested

| Name | Definition | Source |
|---|---|---|
| `JWT_SECRET` | `os.getenv("JWT_SECRET", "dev-insecure-change-me")` | env, has dev default (redacted in prod) — [config.py:42](backend/config.py#L42) |
| `JWT_ALGORITHM` | `"HS256"` | **hard-coded constant, not env** — [config.py:43](backend/config.py#L43) |
| `ACCESS_COOKIE_NAME` | `os.getenv("ACCESS_COOKIE_NAME", "access_token")` | env — [config.py:51](backend/config.py#L51) |
| `REFRESH_COOKIE_NAME` | `os.getenv("REFRESH_COOKIE_NAME", "refresh_token")` | env — [config.py:52](backend/config.py#L52) |
| `ACCESS_TTL_MINUTES` | `int(os.getenv("ACCESS_TTL_MINUTES", "15"))` | env, int-cast — [config.py:46](backend/config.py#L46) |
| `COOKIE_SECURE` | `_bool("COOKIE_SECURE", False)` | env via `_bool` — [config.py:53](backend/config.py#L53) |
| `COOKIE_SAMESITE` | `os.getenv("COOKIE_SAMESITE", "lax")` | env (`lax`\|`strict`\|`none`) — [config.py:54](backend/config.py#L54) |
| `COOKIE_DOMAIN` | `os.getenv("COOKIE_DOMAIN") or None` | env, empty→None — [config.py:55](backend/config.py#L55) |
| `DEFAULT_EVAL_YEAR` | `DEFAULT_EVAL_YEAR = 2026` | **hard-coded, and in the OTHER module** [api/config.py:11](backend/api/config.py#L11) — NOT env, NOT in the auth config |

Also present: `REFRESH_TTL_DAYS`, `STATE_TTL_MINUTES`, `FRONTEND_URL`, and the
`GOOGLE_*` block.

### Correct pattern to add IEQAS token config

Add to [backend/config.py](backend/config.py) (the `import config` module), matching
the existing style — string via `os.getenv(NAME, default)`, bool via `_bool`, int via
`int(os.getenv(...))`. Suggested new section:

```python
# --- IEQAS / SettleOn external token -----------------------------------------
IEQAS_TOKEN_SECRET = os.getenv("IEQAS_TOKEN_SECRET", "")          # verify signature; no dev default → fail closed
IEQAS_TOKEN_ISSUER = os.getenv("IEQAS_TOKEN_ISSUER", "settleon")  # expected `iss`
IEQAS_TOKEN_AUDIENCE = os.getenv("IEQAS_TOKEN_AUDIENCE", "cms")   # expected `aud`
IEQAS_COOKIE_NAME = os.getenv("IEQAS_COOKIE_NAME", "ieqas_token") # separate cookie, no collision with access_token
```

Notes to match the codebase exactly:
- `JWT_ALGORITHM` is hard-coded; if IEQAS uses a fixed alg, hard-code it the same way
  (`IEQAS_TOKEN_ALGORITHM = "HS256"` or `"RS256"`) rather than env.
- The existing `JWT_SECRET` ships a dev default. For an **external-trust** secret prefer
  no usable default (empty string) so a missing env fails verification rather than
  silently trusting a well-known key.
- Then add the corresponding keys to `backend/.env` and the compose `environment:` blocks
  (compose values win over `.env` — see the `load_dotenv` note above).

---

## 2. Alembic

- **In use.** [backend/alembic.ini](backend/alembic.ini): `script_location = alembic`,
  `prepend_sys_path = .`, `sqlalchemy.url =` **empty on purpose** — `env.py` composes the
  URL from `DATABASE_URL` and rewrites to the sync psycopg driver. Run migrations inside
  the backend container.
- Versions dir: [backend/alembic/versions/](backend/alembic/versions/), files
  `0001_..` → `0023_..`.
- **Head revision:** [backend/alembic/versions/0023_tenant_event_todo.py](backend/alembic/versions/0023_tenant_event_todo.py)
  — `revision = "0023"`, `down_revision = "0022"`.
  → **A new migration must set `down_revision = "0023"`** and `revision = "0024"`.
- **How migrations run:** confirmed one-shot compose service in
  [docker-compose.prod.yml:31-56](docker-compose.prod.yml#L31-L56):

  ```yaml
  migrate:
    image: ${DOCKERHUB_USER}/settle-backend:${TAG:-latest}
    command: alembic upgrade head
    depends_on: [ postgres healthy ]
  backend:
    depends_on:
      migrate:
        condition: service_completed_successfully
  ```
  (The base `docker-compose.yml` / `docker-compose.local.yml` have no migrate service —
  it's prod-only. Locally you run `alembic upgrade head` in the container manually.)
- **Hand-written, not autogenerate.** Migrations use raw `op.execute("ALTER TABLE ...")`
  SQL, not `op.create_table`/autogenerate. `alembic.ini` sets a timestamped
  `file_template` for future `alembic revision`, but existing files are hand-authored
  with simple `NNNN` revision ids.
- **Style example** — [0017_user_google_auth.py](backend/alembic/versions/0017_user_google_auth.py):
  module-level `revision`/`down_revision`/`branch_labels = None`/`depends_on = None`,
  docstring header with "Revision ID / Revises / Create Date", `upgrade()` and
  `downgrade()` both raw SQL, downgrade uses `DROP ... IF EXISTS`.

---

## 3. Blast radius — who imports what

### `decode_token` (defined in [api/security.py:59](backend/api/security.py#L59))
Imported by exactly 2 files:
- [api/deps.py:16](backend/api/deps.py#L16) — inside `get_current_user`
- [api/routers/auth.py:31-33](backend/api/routers/auth.py#L31) — OAuth `state` decode + refresh flow (used at lines 107, 192, 233)

### `get_current_user` (defined **only** in [api/deps.py:21](backend/api/deps.py#L21))
Confirmed single definition. Callers:
- [api/routers/auth.py:167](backend/api/routers/auth.py#L167) — `/auth/me`

**Rewriting the BODY of `get_current_user` (same signature `(request, session) -> User`,
still returns a `User`) breaks no caller** — the only external caller is `/auth/me`, and
every other router depends on it transitively through `require_active` /
`get_current_tenant_id`, not directly. See §4 for the exact `User` attributes those
callers read (your JIT-upserted row must populate them).

### `require_active` (defined [api/deps.py:48](backend/api/deps.py#L48))
Directly imported by: admin, home, history, evidence, operations, indicators, tenant,
students, uploads, visa, student_records, operator routers. `operator.py:38` wraps it in
`require_operator` (then checks `user.role == "super_admin"`, [operator.py:40](backend/api/routers/operator.py#L40)).

### `get_current_tenant_id` (defined [api/deps.py:54](backend/api/deps.py#L54))
Imported by ~18 routers (admin, dropout, home, history, evidence, law_education,
operations, language, notifications, indicators, illegal_stay, nationality, tenant,
students, uploads, visa, student_records, tuition, users). This is the dominant tenant-
scoping dependency. It chains `require_active` → `get_current_user`, so all three sit on
top of the one `get_current_user` you're rewriting.

### Anything importing from `api.security` besides deps.py and routers/auth.py?
**No.** Grep for `api.security` across `backend/` returns only
[api/deps.py:16](backend/api/deps.py#L16) and
[api/routers/auth.py:31](backend/api/routers/auth.py#L31).
→ **Phase 2 teardown of `api.security` touches exactly those two files.**

---

## 4. Current-user object contract (what your JIT-upserted `User` must supply)

`User` model: [backend/models/foundation.py:67-95](backend/models/foundation.py#L67-L95).
Relevant columns + constraints:
- `id` UUID PK (server default `gen_random_uuid()`)
- `tenant_id` UUID **nullable** FK → tenants (`ondelete=RESTRICT`)
- `email` `String(255)` **UNIQUE, NOT NULL** ← must be set on JIT upsert
- `name` `String(100)` nullable
- `role` `String(30)` NOT NULL, check `IN ('super_admin','admin','international_office_member')`
- `status` `String(20)` NOT NULL, server default `'pending'`, check `IN ('pending','active','inactive')`
- `google_sub` `String(255)` unique nullable
- `last_login_at` timestamptz nullable

**Attributes actually read off the injected user across the app:**

- In **protected routers** (the ones behind `require_active`/`get_current_tenant_id`):
  only `.id`, `.tenant_id`, `.role`, `.status` — confirmed. `.status` is read inside
  `require_active`; `.tenant_id` inside `get_current_tenant_id`; `.role` only in
  `operator.py:40`; `.id` is passed as `actor_user_id=user.id` for audit logs in
  evidence, indicators, visa, operations, admin, home, uploads, students,
  student_records, tenant. **The earlier audit holds for protected routers.**

- **Exception — `/auth/me`** ([auth.py:167-181](backend/api/routers/auth.py#L167-L181))
  additionally reads `.name` and `.email` (returns id, name, email, role, status,
  tenant_id). The Google login callback (`auth.py:144-155`) also touches `.google_sub`
  and `.last_login_at`, but that path is Google-specific and won't run for the IEQAS
  token flow.

**Implication for the JIT upsert:** to satisfy DB constraints **and** `/auth/me`, the
upserted row needs at minimum: `email` (unique, not null), a valid `role`, `status='active'`
(so `require_active` passes), a `tenant_id` (else every `get_current_tenant_id` route 403s
with "operator accounts have no tenant scope"), and ideally `name` (so `/auth/me` isn't
null). `id` and `last_login_at`/`google_sub` can be left to defaults/NULL.

---

## 5. Cookie reading & middleware

- **Confirmed:** `get_current_user` reads the cookie via
  `request.cookies.get(config.ACCESS_COOKIE_NAME)` —
  [api/deps.py:29](backend/api/deps.py#L29), with `config.ACCESS_COOKIE_NAME` from
  [config.py:51](backend/config.py#L51).
- **No tenant/auth middleware exists.** The only middleware registered is `CORSMiddleware`
  ([main.py:60-66](backend/main.py#L60-L66)). Grep for `middleware`/`Middleware` across
  `backend/` returns **only** `main.py`. **There is no `TenantMiddleware`** and no
  `BaseHTTPMiddleware` auth layer — tenant scoping is done purely via the FastAPI
  dependency `get_current_tenant_id`, per-route, not in middleware.
- **Introducing a separate `ieqas_token` cookie is safe:** nothing globally inspects
  cookies. `get_current_user` reads only `ACCESS_COOKIE_NAME`; `set_auth_cookies` /
  `clear_auth_cookies` ([api/security.py:78-94](backend/api/security.py#L78-L94)) touch
  only `ACCESS_COOKIE_NAME` + `REFRESH_COOKIE_NAME`. A new cookie name won't collide, and
  no middleware assumes only the access cookie exists (there is no such middleware).
  CORS already sends `allow_credentials=True`, so an extra credentialed cookie needs no
  CORS change.

### One caveat to design around
There is no separate `ieqas`-only entrypoint today — every protected route resolves auth
through the single `get_current_user`. If you want both cookies accepted during
transition, the natural seam is to make `get_current_user`'s **body** try the IEQAS cookie
first (verify with `IEQAS_TOKEN_SECRET`/issuer/audience, JIT-upsert the `User`, return it)
and fall back to the existing access-cookie path — keeping the signature and `User` return
type identical so all §3 callers are untouched.
