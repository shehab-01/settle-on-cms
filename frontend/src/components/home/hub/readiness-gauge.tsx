"use client";

import { useUIStore } from "@/stores/ui-store";
import { DEMO_SCENARIOS, READINESS_BARS } from "@/data/home";
import { useHomeSummary } from "@/lib/api/home";

type Bar = { key: string; value: string; name: string; pct: number };

/**
 * Hero 인증 준비도 gauge — big /100 score + the 5 indicator bars.
 * `live` = real /home/summary; the 안정/주의/위험 demo presets keep the original
 * scenario numbers. No D-day countdown / month-over-month delta — those depend on
 * data the backend doesn't store yet (compliance milestones off; no snapshot
 * history), so we omit them rather than fabricate.
 */
export function ReadinessGauge() {
  const scenario = useUIStore((s) => s.demoScenario);
  const live = useHomeSummary();

  let score: string;
  let statusLabel: string;
  let bars: Bar[];

  if (scenario === "live") {
    score = live?.score != null ? String(live.score) : "—";
    statusLabel = live ? live.status_label : "불러오는 중…";
    bars = (live?.bars ?? []).map((b) => ({
      key: b.key,
      value: b.has_data ? `${b.score}/${b.max}` : "—",
      name: b.name,
      pct: b.pct,
    }));
  } else {
    const d = DEMO_SCENARIOS[scenario];
    score = String(d.score);
    statusLabel = d.statusLabel;
    bars = READINESS_BARS.map((b) => ({ key: b.name, ...b }));
  }

  return (
    <div className="rounded-xl bg-gradient-to-br from-[#1E3A8A] to-[#2563EB] px-7 py-6 text-white shadow-[0_8px_20px_rgba(37,99,235,.22)]">
      <div className="flex flex-wrap items-start justify-between gap-6">
        <div>
          <div className="mb-1.5 text-[11px] font-bold uppercase tracking-[.08em] opacity-65">
            교육국제화 인증 준비도
          </div>
          <div className="flex items-baseline gap-1.5">
            <span className="text-[52px] font-black leading-none tracking-[-2px]">{score}</span>
            <span className="text-lg font-semibold opacity-65">점</span>
          </div>
          <div className="mt-2 text-xs font-semibold opacity-85">{statusLabel}</div>
        </div>

        <div className="grid flex-1 grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3 lg:max-w-[540px] lg:grid-cols-5">
          {bars.map((b) => (
            <div key={b.key}>
              <div className="mb-1.5 text-[10px] font-semibold opacity-70">{b.name}</div>
              <div className="h-1 overflow-hidden rounded-[3px] bg-white/20">
                <div className="h-full rounded-[3px] bg-white" style={{ width: `${b.pct}%` }} />
              </div>
              <div className="mt-1 text-[10px] font-bold">{b.value}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
