"use client";

import { Users, IdCard, FileText, SlidersHorizontal } from "lucide-react";

import { TenantLink as Link } from "@/components/common/tenant-link";
import { cn } from "@/lib/utils";

const ACTIONS = [
  { icon: Users, title: "학생관리", sub: "명단 · 위험학생", href: "/dashboard/students", bg: "bg-blue-lt", fg: "text-blue" },
  { icon: IdCard, title: "비자관리", sub: "만료 · 연장 · 예약", href: "/dashboard/visa", bg: "bg-orange-lt", fg: "text-orange" },
  { icon: FileText, title: "보고서", sub: "제출자료 · 이력", href: "/dashboard/history/docs", bg: "bg-purple-lt", fg: "text-purple" },
  { icon: SlidersHorizontal, title: "인증지표", sub: "트랙별 종합 판정", href: "/dashboard/indicators", bg: "bg-green-lt", fg: "text-green" },
];

/** Quick Action — direct entry points into the main workflows. */
export function QuickActions() {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {ACTIONS.map((a) => {
        const Icon = a.icon;
        return (
          <Link
            key={a.title}
            href={a.href}
            className="flex items-center gap-3.5 rounded-xl border border-slate-200 bg-white p-4 transition hover:-translate-y-0.5 hover:border-blue hover:shadow-[0_6px_20px_rgba(37,99,235,.10)]"
          >
            <span
              className={cn(
                "flex size-[38px] shrink-0 items-center justify-center rounded-[9px]",
                a.bg,
                a.fg,
              )}
            >
              <Icon className="size-[18px]" />
            </span>
            <div className="min-w-0">
              <div className="text-[13px] font-bold text-slate-900">{a.title}</div>
              <div className="truncate text-[11px] font-medium text-slate-400">{a.sub}</div>
            </div>
          </Link>
        );
      })}
    </div>
  );
}
