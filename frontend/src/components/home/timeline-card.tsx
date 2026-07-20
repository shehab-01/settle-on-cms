"use client";

import * as React from "react";
import { CalendarDays } from "lucide-react";

import { TenantLink as Link } from "@/components/common/tenant-link";

import { getTimeline, type TimelineItem } from "@/lib/api/home";
import { cn } from "@/lib/utils";

// type accent — derived(slate): auto-detected · compliance(amber): IEQAS cycle ·
// custom(blue): office to-do
const DOT: Record<TimelineItem["type"], string> = {
  derived: "bg-slate-400",
  compliance: "bg-amber-ink",
  custom: "bg-blue",
};

function fmtDate(iso: string): string {
  const [, m, d] = iso.split("-");
  return `${Number(m)}/${Number(d)}`;
}

export function TimelineCard() {
  const [items, setItems] = React.useState<TimelineItem[] | null>(null);

  React.useEffect(() => {
    getTimeline()
      .then(setItems)
      .catch(() => setItems([]));
  }, []);

  const preview = (items ?? []).slice(0, 6);

  return (
    <div className="rounded-xl border border-slate-100 bg-white p-[18px] shadow-[0_1px_2px_rgba(16,24,40,.05)]">
      <div className="mb-[10px] flex items-center justify-between">
        <div className="text-[13.5px] font-bold tracking-tight text-slate-800">
          업무 타임라인 <span className="font-semibold text-slate-400">(30일)</span>
        </div>
        <Link
          href="/dashboard/calendar"
          className="flex items-center gap-1 rounded-[7px] px-2 py-1 text-[10.5px] font-bold text-blue transition hover:bg-blue-lt"
        >
          <CalendarDays className="size-3" /> 캘린더
        </Link>
      </div>

      {items === null ? (
        <div className="py-3 text-[11.5px] font-semibold text-slate-400">불러오는 중…</div>
      ) : preview.length === 0 ? (
        <div className="py-3 text-[11.5px] font-semibold text-slate-400">
          예정된 일정이 없습니다.
        </div>
      ) : (
        preview.map((t) => {
          const row = (
            <>
              <div className="w-9 shrink-0 text-[10.5px] font-extrabold leading-[1.4] text-blue">
                {fmtDate(t.date)}
              </div>
              <span className={cn("size-1.5 shrink-0 rounded-full", DOT[t.type])} />
              <div className="min-w-0 flex-1 truncate text-[11.5px] font-semibold leading-[1.4] text-slate-600 group-hover:text-blue">
                {t.label}
              </div>
            </>
          );
          const cls =
            "group flex items-center gap-[9px] border-b border-slate-100 py-[9px] last:border-none";
          return t.href ? (
            <Link key={`${t.type}-${t.id ?? t.date + t.label}`} href={t.href} className={cls}>
              {row}
            </Link>
          ) : (
            <div key={`${t.type}-${t.id ?? t.date + t.label}`} className={cls}>
              {row}
            </div>
          );
        })
      )}
    </div>
  );
}
