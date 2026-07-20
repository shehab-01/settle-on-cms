import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

/**
 * Route protection (UX-level). Presence of the IEQAS cookie = "logged in".
 * The backend is the real gate — a present-but-invalid cookie still gets 401s,
 * and the axios error/redirect handles that. We deliberately do NOT decode the
 * JWT here (no secret in the edge runtime). Role gating for /admin is done by
 * AdminGuard (client) + backend require_operator.
 */
const IEQAS_COOKIE = "ieqas_token";

export function middleware(req: NextRequest) {
  if (!req.cookies.has(IEQAS_COOKIE)) {
    const url = req.nextUrl.clone();
    url.pathname = "/login";
    url.search = "";
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = {
  // Also match the tenant-prefixed dashboard paths. next.config rewrites run
  // AFTER middleware, so without these the cookie gate would never fire on a
  // /{slug}/dashboard entry. (/admin is not slug-prefixed — global console.)
  matcher: [
    "/dashboard",
    "/dashboard/:path*",
    "/admin",
    "/admin/:path*",
    "/:slug/dashboard",
    "/:slug/dashboard/:path*",
  ],
};
