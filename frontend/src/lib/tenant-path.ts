/**
 * Tenant-slug URL helpers.
 *
 * The CMS is entered at a tenant-prefixed URL like `/gangseo/dashboard`. A
 * Next.js rewrite (next.config.ts) maps `/:slug/dashboard/*` back onto the real
 * `/dashboard/*` pages, so the slug is DISPLAY ONLY — the signed-in user's
 * tenant (from the session cookie) is the actual scoping authority on the backend.
 *
 * These are pure functions (no React) so they work in both server and client
 * code. The client hooks live in `@/hooks/use-tenant`.
 */

/** URL segments that live *directly under* a tenant slug (`/{slug}/dashboard/…`). */
const TENANT_PREFIXES = ["dashboard"] as const;

function isPrefix(seg: string | undefined): boolean {
  return !!seg && (TENANT_PREFIXES as readonly string[]).includes(seg);
}

/**
 * Split a pathname into its tenant slug (if any) and the un-prefixed base path.
 *
 *   /gangseo/dashboard/students → { slug: "gangseo", base: "/dashboard/students" }
 *   /dashboard/students         → { slug: null,      base: "/dashboard/students" }
 *   /login                      → { slug: null,      base: "/login" }
 */
export function splitTenantPath(pathname: string): {
  slug: string | null;
  base: string;
} {
  const segs = pathname.split("/").filter(Boolean);
  // already an un-prefixed known route (/dashboard/…) — no slug present
  if (isPrefix(segs[0])) return { slug: null, base: pathname };
  // /{slug}/dashboard/… — slug is the first segment
  if (segs.length >= 2 && isPrefix(segs[1])) {
    return { slug: segs[0], base: "/" + segs.slice(1).join("/") };
  }
  return { slug: null, base: pathname };
}

/**
 * Prefix an internal `/dashboard/…` href with the given slug. No-op when there
 * is no slug or the href isn't a tenant route (external, /login, /admin, etc.),
 * so it's always safe to wrap an href.
 */
export function withTenant(
  slug: string | null | undefined,
  href: string,
): string {
  if (!slug) return href;
  const isTenantRoute = TENANT_PREFIXES.some(
    (p) => href === `/${p}` || href.startsWith(`/${p}/`),
  );
  if (!isTenantRoute) return href;
  return `/${slug}${href}`;
}
