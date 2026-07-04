"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { secondaryNav, type CertGroupId } from "@/config/navigation";
import { cn } from "@/lib/utils";

type SecondarySidebarProps = {
  group: CertGroupId;
  onNavigate?: () => void;
  /** on desktop this is a fixed rail; inside the mobile sheet it's full-width */
  variant?: "rail" | "sheet";
};

export function SecondarySidebar({
  group,
  onNavigate,
  variant = "rail",
}: SecondarySidebarProps) {
  const pathname = usePathname();
  const cfg = secondaryNav[group];

  const exactMatch = cfg.items.some((i) => i.href === pathname);

  return (
    <aside
      className={cn(
        "shrink-0 overflow-y-auto bg-slate-50",
        variant === "rail" && "h-full w-[11.5rem] border-r border-slate-200",
      )}
    >
      <div className="px-[18px] pb-[10px] pt-[18px]">
        <div className="text-xs font-bold uppercase tracking-[.04em] text-slate-800">
          {cfg.title}
        </div>
      </div>

      <div className="pt-1">
        {cfg.items.map((item, idx) => {
          const active = exactMatch ? pathname === item.href : idx === 0;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
              className={cn(
                "mr-[10px] flex items-center rounded-r-[20px] px-[18px] py-2 text-[12.5px] font-medium text-slate-600 transition",
                "hover:bg-white hover:text-slate-800",
                active &&
                  "bg-white font-bold text-blue shadow-[0_1px_2px_rgba(16,24,40,.05)]",
              )}
            >
              {item.label}
            </Link>
          );
        })}
      </div>
    </aside>
  );
}
