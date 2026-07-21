"use client";

import { usePathname } from "next/navigation";
import { ChevronRight, ShieldCheck } from "lucide-react";

import {
  primaryNav,
  activeGroupFromPath,
  type PrimaryItem,
  type PhaseBadge,
} from "@/config/navigation";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { splitTenantPath } from "@/lib/tenant-path";
import { cn } from "@/lib/utils";

function PhaseBadgePill({ badge }: { badge: PhaseBadge }) {
  return (
    <span
      className={cn(
        "ml-1 rounded-full px-[7px] py-[1.5px] text-[9px] font-bold tracking-[.02em]",
        badge.tone === "phase-b"
          ? "bg-[#E0F4F8] text-[#0C7B93]"
          : "bg-purple-lt text-purple",
      )}
    >
      {badge.text}
    </span>
  );
}

type PrimarySidebarProps = {
  /** fired after any nav click — used to close the mobile sheet */
  onNavigate?: () => void;
};

export function PrimarySidebar({ onNavigate }: PrimarySidebarProps) {
  // active-state compares the un-prefixed base, so /{slug}/dashboard/… matches
  // the same nav items as /dashboard/… . TenantLink handles re-adding the slug.
  const { base } = splitTenantPath(usePathname());
  const activeGroup = activeGroupFromPath(base);

  function isItemActive(item: PrimaryItem): boolean {
    if (item.type === "link" || item.type === "cert") return base === item.href;
    if (item.type === "group") return activeGroup === item.id;
    return false;
  }

  return (
    <nav className="h-full w-[13rem] shrink-0 overflow-y-auto border-r border-slate-200 bg-white py-[14px]">
      {primaryNav.map((section, si) => (
        <div key={section.label}>
          {section.divider && <div className="mx-[18px] my-[10px] h-px bg-slate-100" />}
          <div
            className={cn(
              "px-[18px] pb-[7px] pt-4 text-[10px] font-bold uppercase tracking-[.08em] text-slate-400",
              si === 0 && "pt-0.5",
            )}
          >
            {section.label}
            {section.badge && <PhaseBadgePill badge={section.badge} />}
          </div>

          {section.items.map((item) => {
            const active = isItemActive(item);

            if (item.type === "cert") {
              return (
                <Link
                  key={item.label}
                  href={item.href}
                  onClick={onNavigate}
                  className={cn(
                    "mx-2 my-1 flex items-center gap-2.5 rounded-[7px] border px-3 py-2.5 text-[13px] font-semibold transition-colors",
                    active
                      ? "border-blue-md bg-blue-lt font-bold text-blue"
                      : "border-transparent text-slate-700 hover:border-blue-md hover:bg-blue-lt hover:text-blue",
                  )}
                >
                  <ShieldCheck className="size-4.5 shrink-0" />
                  <span>{item.label}</span>
                  <span
                    className={cn(
                      "ml-auto rounded-full px-1.5 py-px text-[9px] font-bold tracking-[.02em]",
                      active ? "bg-white text-blue" : "bg-blue-lt text-blue",
                    )}
                  >
                    {item.badge}
                  </span>
                </Link>
              );
            }

            if (item.type === "locked") {
              return (
                <div
                  key={item.label}
                  aria-disabled
                  title="Phase 1-B/1-C에서 개발 예정입니다."
                  className="relative flex cursor-not-allowed items-center px-[18px] py-2 text-[13px] font-medium text-slate-600 opacity-40"
                >
                  {item.label}
                  {item.badge && (
                    <span className="ml-auto rounded-full bg-purple-lt px-[7px] py-[1.5px] text-[9px] font-bold text-purple">
                      {item.badge}
                    </span>
                  )}
                </div>
              );
            }

            const href = item.type === "link" ? item.href : item.basePath;

            return (
              <Link
                key={item.label}
                href={href}
                onClick={onNavigate}
                className={cn(
                  "relative flex items-center px-[18px] py-2 text-[13px] font-medium text-slate-600 transition-colors",
                  "hover:bg-slate-50 hover:text-slate-800",
                  active &&
                    "bg-blue-lt font-bold text-blue before:absolute before:inset-y-0 before:left-0 before:w-[3px] before:bg-blue before:content-['']",
                )}
              >
                {item.label}
                {item.type === "group" && (
                  <ChevronRight
                    className={cn(
                      "ml-auto size-[13px] shrink-0",
                      active ? "text-blue" : "text-slate-300",
                    )}
                  />
                )}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}
