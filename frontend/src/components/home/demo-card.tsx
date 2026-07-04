"use client";

import { useUIStore } from "@/stores/ui-store";
import { DEMO_BUTTONS, JULY_TIMELINE } from "@/data/home";
import { cn } from "@/lib/utils";

export function DemoCard() {
  const scenario = useUIStore((s) => s.demoScenario);
  const setScenario = useUIStore((s) => s.setDemoScenario);

  return (
    <div className="rounded-xl bg-slate-800 p-4 text-white">
      <div className="mb-[9px] text-[10.5px] font-bold uppercase tracking-[.03em] text-slate-300">
        데모 모드 시나리오
      </div>
      {DEMO_BUTTONS.map((b) => (
        <button
          key={b.id}
          onClick={() => setScenario(b.id)}
          className={cn(
            "mb-[7px] block w-full rounded-[7px] border px-3 py-2 text-left text-[11.5px] font-bold transition last:mb-0",
            scenario === b.id
              ? "border-blue bg-blue text-white"
              : "border-white/10 bg-white/[.06] text-white hover:bg-white/[.12]",
          )}
        >
          {b.label}
        </button>
      ))}
    </div>
  );
}

export function TimelineCard() {
  return (
    <div className="rounded-xl border border-slate-100 bg-white p-[18px] shadow-[0_1px_2px_rgba(16,24,40,.05)]">
      <div className="mb-[10px] text-[13.5px] font-bold tracking-tight text-slate-800">
        7월 업무 타임라인
      </div>
      {JULY_TIMELINE.map((t) => (
        <div
          key={t.date}
          className="flex gap-[11px] border-b border-slate-100 py-[9px] last:border-none"
        >
          <div className="w-9 shrink-0 text-[10.5px] font-extrabold leading-[1.4] text-blue">
            {t.date}
          </div>
          <div className="text-[11.5px] font-semibold leading-[1.4] text-slate-600">
            {t.desc}
          </div>
        </div>
      ))}
    </div>
  );
}
