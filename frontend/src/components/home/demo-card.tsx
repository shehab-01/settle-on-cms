"use client";

import { useUIStore } from "@/stores/ui-store";
import { DEMO_BUTTONS } from "@/data/home";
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
