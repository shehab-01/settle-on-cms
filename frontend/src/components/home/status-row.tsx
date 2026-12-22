"use client";

import { ChevronRight } from "lucide-react";

import { useUIStore } from "@/stores/ui-store";
import { DEMO_SCENARIOS, STATUS_SEGMENTS } from "@/data/home";
import { useOwnVerdict } from "@/components/ieqas/use-verdict";
import type { VerdictValue } from "@/lib/api/ieqas";
import { cn } from "@/lib/utils";

// The v2.3 track verdict → the four tiers (WO §4; the old v2.2 status is gone).
const TIER: Record<VerdictValue, (typeof STATUS_SEGMENTS)[number]["key"]> = {
  pass: "stable",
  not_designated: "stable",
  on_hold: "watch",
  incomplete: "watch",
  fail_candidate: "warning",
  fail: "risk",
  designated: "risk",
};

export function StatusRow() {
  const scenario = useUIStore((s) => s.demoScenario);
  const { verdict } = useOwnVerdict();

  // live tier comes from the school's track verdict; while loading, highlight nothing rather than a wrong tier.
  const current =
    scenario === "live" ? (verdict ? TIER[verdict.verdict] : null) : DEMO_SCENARIOS[scenario].status;

  return (
    <div className="mb-[18px] flex items-stretch gap-2">
      {STATUS_SEGMENTS.map((seg, i) => {
        const isCurrent = seg.key === current;
        return (
          <div key={seg.key} className="flex flex-1 items-stretch gap-2">
            <div
              className={cn(
                "relative flex-1 rounded-xl border-[1.5px] border-slate-100 bg-white px-[10px] py-[14px] text-center text-slate-300 transition-transform",
                isCurrent && "-translate-y-[3px] border-0 text-white shadow-[0_2px_6px_rgba(16,24,40,.06)]",
              )}
              style={isCurrent ? { background: seg.color } : undefined}
            >
              {isCurrent && (
                <span className="absolute -top-[9px] left-1/2 -translate-x-1/2 rounded-full bg-slate-900 px-[9px] py-0.5 text-[9px] font-extrabold tracking-[.03em] text-white">
                  NOW
                </span>
              )}
              <div className="text-[13px] font-extrabold tracking-tight">{seg.label}</div>
              <div
                className={cn(
                  "mt-[3px] text-[10px] font-semibold",
                  isCurrent ? "text-white/85" : "text-slate-300",
                )}
              >
                {seg.sub}
              </div>
            </div>
            {i < STATUS_SEGMENTS.length - 1 && (
              <div className="flex items-center text-slate-300">
                <ChevronRight className="size-[15px]" />
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
