import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

/**
 * Route protection (UX-level). Presence of the session cookie = "logged in".
 * The backend is the real gate — a present-but-invalid cookie still gets 401s
 * (and the backend deletes it), and the axios interceptor sends the user to
 * /login. We deliberately do NOT verify the token here (no secret in the edge
 * runtime). Role gating for /admin is AdminGuard (client) + backend require_operator.
 */
const SESSION_COOKIE = "cms_session";

export function middleware(req: NextRequest) {
  if (!req.cookies.has(SESSION_COOKIE)) {
    const url = req.nextUrl.clone();
    const next = req.nextUrl.pathname + req.nextUrl.search;
    url.pathname = "/login";
    url.search = "";
    url.searchParams.set("next", next);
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
