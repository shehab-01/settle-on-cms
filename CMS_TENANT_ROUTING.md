# CMS Tenant Routing — Investigation Findings

_Investigation only. No code changed._
_Question: `/gangseo/dashboard` 404s — what tenant-prefixed routing exists, and how do the non-prefixed pages work?_

## TL;DR

- **No `[tenant]` (or `[slug]`) dynamic segment exists anywhere** under `frontend/src/app/`. It was never created.
- **Only `/dashboard/**` resolves.** The working pages live in the `(dashboard)` route group → `frontend/src/app/(dashboard)/dashboard/**`.
- `/{tenant}/dashboard` is a **hard 404**: no matching route file, and the path doesn't even match the middleware `matcher`, so middleware never runs for it.
- **Tenant is resolved 100% from the `ieqas_token` cookie (backend `tkey`).** The frontend reads **no** tenant value from the URL for data — every API call just hits the backend with `withCredentials: true` and the cookie scopes the data.
- **Consequence:** the existing dashboard pages would render **unchanged** under a `/{slug}/` prefix — the cookie scopes the data regardless of the URL. The only wiring that breaks is that nav links are hardcoded to `/dashboard/...` (they'd drop the slug on click).

---

## 1. Route structure

`(...)` = Next.js **route group** — organizational only, contributes **nothing** to the URL. So `(dashboard)/dashboard/page.tsx` serves at `/dashboard`, not `/(dashboard)/dashboard`.

```
frontend/src/app/
├─ layout.tsx                      # root layout
├─ page.tsx                        # "/"  (landing / redirect)
├─ login/page.tsx                  # /login
├─ pending/page.tsx                # /pending
├─ admin/                          # /admin (+ layout.tsx, AdminGuard)
│   └─ page.tsx
└─ (dashboard)/                    # route group — NOT in the URL
    ├─ layout.tsx                  # wraps everything in <AppShell>
    └─ dashboard/
        ├─ page.tsx                # /dashboard          ← the home you've been testing
        ├─ calendar/page.tsx       # /dashboard/calendar
        ├─ indicators/page.tsx     # /dashboard/indicators
        ├─ students/page.tsx       # /dashboard/students
        ├─ students/[id]/page.tsx  # /dashboard/students/:id
        ├─ users/page.tsx , users/[id]/page.tsx
        ├─ upload/page.tsx , settings/page.tsx
        ├─ visa/**    (page + list/alert/expire/change/extension/appointment)
        ├─ dropout/** (page + list/risk/alert)
        ├─ illegal-stay/** (page + risk/alert/report)
        ├─ tuition/**, language/**, law-education/**, nationality/**
        ├─ operations/** (page + audit/complaint/counsel/notice/alertlog)
        └─ history/**  (page + action/docs/request)
```

- **No `[tenant]` / `[slug]` folder** — confirmed by globbing every `page.tsx`. The **only** dynamic segments are `students/[id]` and `users/[id]` (student/user detail).
- **Working dashboard** = `(dashboard)/dashboard/**`. Renders at `/dashboard`. There is no `(app)/...` group.
- **Definitive:** `/dashboard` resolves; `/{tenant}/dashboard` does **not** — 404.

## 2. Is there an empty `[tenant]` stub?

No. There is nothing to show — the segment was **never implemented**. There are no re-export/wrapper pages for a tenant prefix.

## 3. How tenant is resolved today

**Cookie only — the URL carries no tenant.**

- `frontend/src/lib/axiosInstance.ts` — single axios instance: `baseURL: NEXT_PUBLIC_API_URL`, `withCredentials: true`. Every API module (`lib/api/*.ts`) calls relative paths like `/tenant/config`, `/home/summary`, `/students`. The `ieqas_token` cookie rides along and the backend derives the tenant from its `tkey`. **No API call passes a tenant/slug** from the URL.
- `useParams` is used in exactly two places — `students/[id]` and `users/[id]` — and only to read the **record id**, never a tenant.
- `usePathname` is used only for **nav-highlight** logic in `app-shell.tsx`, `primary-sidebar.tsx`, `secondary-sidebar.tsx` — cosmetic active-state, not data scoping.
- Nav hrefs are **hardcoded absolute** in `config/navigation.ts`: `/dashboard`, `/dashboard/students`, `/dashboard/illegal-stay/risk`, … (no slug).
- Note: `TenantConfig` has a `slug` field, but it comes from the backend **response body** (`GET /tenant/config`), not from the URL.

**Answer to "would the same pages work under `/{slug}/`?"** → **Yes, data-wise, unchanged.** The cookie scopes everything. The one gap is navigation: because nav `href`s are hardcoded to `/dashboard/...`, the first nav click would drop the `/{slug}` prefix (see §5).

## 4. Middleware

`frontend/src/middleware.ts` — full logic:

```ts
const IEQAS_COOKIE = "ieqas_token";
export function middleware(req) {
  if (!req.cookies.has(IEQAS_COOKIE)) {        // cookie missing → /login
    const url = req.nextUrl.clone();
    url.pathname = "/login"; url.search = "";
    return NextResponse.redirect(url);
  }
  return NextResponse.next();                   // present → pass (UX gate only)
}
export const config = {
  matcher: ["/dashboard", "/dashboard/:path*", "/admin", "/admin/:path*"],
};
```

- It does **nothing** with any URL tenant segment. Presence check on the cookie only; it deliberately does **not** decode the JWT (comment: no secret in edge runtime). Backend is the real gate.
- **A `/{slug}/dashboard` path does NOT match the `matcher`** (`/dashboard...` only) → **middleware doesn't run** for it. Combined with no route file, the result is a 404, and such a path would also **not** get the cookie-gate redirect. So today `/{slug}/dashboard` neither passes nor is protected by middleware — it simply doesn't exist.

## 5. Cleanest way to serve `/{slug}/dashboard`

### Recommendation: **(a) Next.js rewrite** `/:slug/dashboard/:path* → /dashboard/:path*`

`next.config.ts` is currently just `{ output: "standalone" }`. Add an `async rewrites()` that maps the prefixed path to the real one internally. The browser keeps showing `/gangseo/dashboard` (display), while Next serves the existing `(dashboard)/dashboard/**` page (authority = cookie). No page files move, no components change.

**Why this over the alternatives:**

- **(b) Build out a `[tenant]` route group** — most invasive. You'd duplicate or re-export ~45 `page.tsx` files (or move them into `[tenant]/`), touch the `(dashboard)` layout, and thread a param nobody consumes. High churn for zero data benefit since scoping is cookie-based. Reject.
- **(c) Middleware rewrite** — workable (rewrite in `middleware.ts` + extend the `matcher` to include `/:slug/dashboard/:path*`), but it splits routing logic between middleware and config and runs on every matched request. A static `next.config` rewrite is simpler and declarative. Prefer (a); reach for (c) only if you need per-request logic (e.g. reject unknown slugs at the edge).

**Two caveats to handle with the rewrite:**

1. **Middleware matcher must be extended.** Today `matcher` is `/dashboard...` only. If you rewrite `/gangseo/dashboard → /dashboard` at the `next.config` level, note that config rewrites run **after** middleware. So to keep the cookie gate on the prefixed URL, add `/:slug/dashboard/:path*` (and admin) to the middleware `matcher`, or the gate won't fire on the prefixed path.
2. **Nav links drop the slug.** All `href`s in `config/navigation.ts` are hardcoded `/dashboard/...`. After landing on `/gangseo/dashboard`, the first sidebar click navigates to `/dashboard` (slug gone). If you want the slug to **persist** in the address bar across navigation, you must either (i) make nav hrefs slug-aware (prefix with the current slug from `usePathname`), or (ii) accept that the prefix is only an entry point and the app "settles" onto `/dashboard`. Decide based on whether the slug must stay visible.

### Slug vs. cookie authority

**Validate the URL slug against the cookie's `tkey` — URL is display, cookie is authority.** The rewrite alone does **not** check that `/gangseo/` matches the logged-in tenant; without a check, a user authenticated as tenant B could type `/gangseo/dashboard` and see **their own (tenant B)** data under a "gangseo" URL — misleading, since the cookie silently wins. Add a guard (edge middleware or a small server check) that compares the URL slug to the tenant derived from `ieqas_token`; on mismatch, redirect to the correct `/{realSlug}/dashboard` or 404. The backend already exposes the authoritative slug via `GET /tenant/config`.

---

### Files referenced

- `frontend/src/app/(dashboard)/dashboard/**` — the real, working pages
- `frontend/src/middleware.ts` — cookie-presence gate, `matcher` = `/dashboard...`, `/admin...`
- `frontend/next.config.ts` — `{ output: "standalone" }` (no rewrites yet)
- `frontend/src/lib/axiosInstance.ts` — cookie-scoped API client (`withCredentials`)
- `frontend/src/lib/api/*.ts` — all relative paths, no URL tenant
- `frontend/src/config/navigation.ts` — hardcoded `/dashboard/...` hrefs
