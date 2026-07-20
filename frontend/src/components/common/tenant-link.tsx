"use client";

import * as React from "react";
import Link from "next/link";

import { useTenantHref } from "@/hooks/use-tenant";

type TenantLinkProps = Omit<React.ComponentProps<typeof Link>, "href"> & {
  href: string;
};

/**
 * Drop-in replacement for next/link that keeps the tenant slug in the URL.
 * Swap `import Link from "next/link"` → `import { TenantLink as Link } from
 * "@/components/common/tenant-link"` in any component that links to `/dashboard/…`
 * routes. Non-tenant hrefs (/login, external) pass through untouched.
 */
export function TenantLink({ href, ...rest }: TenantLinkProps) {
  const toTenant = useTenantHref();
  return <Link href={toTenant(href)} {...rest} />;
}

export default TenantLink;
