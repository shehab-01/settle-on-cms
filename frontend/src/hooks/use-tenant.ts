"use client";

import { usePathname } from "next/navigation";

import { splitTenantPath, withTenant } from "@/lib/tenant-path";

/** The tenant slug in the current URL, or null on un-prefixed routes. */
export function useTenantSlug(): string | null {
  return splitTenantPath(usePathname()).slug;
}

/**
 * Returns a function that prefixes `/dashboard/…` hrefs with the current URL's
 * tenant slug, so navigation KEEPS the slug (e.g. clicking around from
 * `/gangseo/dashboard` stays under `/gangseo/…` instead of dropping to
 * `/dashboard`). No-op when there's no slug in the URL.
 */
export function useTenantHref(): (href: string) => string {
  const slug = useTenantSlug();
  return (href: string) => withTenant(slug, href);
}
