import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",

  // Tenant-slug-in-URL: serve the existing /dashboard/* pages under a
  // /{slug}/dashboard/* prefix. The slug is DISPLAY ONLY — the session cookie
  // (the signed-in user's tenant) scopes the data on the backend. The bare /dashboard/* routes stay
  // valid (bootstrap entry + backward-compat); AppShell upgrades them to the
  // correct /{slug}/… once /auth/me resolves.
  //
  // NOT slug-prefixed: /admin — it's the global super-admin console, not a
  // per-tenant surface.
  async rewrites() {
    return [
      { source: "/:slug/dashboard", destination: "/dashboard" },
      { source: "/:slug/dashboard/:path*", destination: "/dashboard/:path*" },
    ];
  },
};

export default nextConfig;
