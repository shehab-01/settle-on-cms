"use client";

import { TenantLink as Link } from "@/components/common/tenant-link";
import { useUIStore } from "@/stores/ui-store";
import { DEMO_SCENARIOS, READINESS_BARS, NEXT_ACTIONS } from "@/data/home";
import { useHomeSummary } from "@/lib/api/home";

type Bar = { key: string; value: string; name: string; pct: number };
type Action = { label: string; cta: string; href: string };

export function ReadinessCard() {
  const scenario = useUIStore((s) => s.demoScenario);
  const live = useHomeSummary();

  // live = real /home/summary (bars from indicator margins, label from the real
  // certification verdict); demo presets keep the original hardcoded scenarios.
  let score: string;
  let statusLabel: string;
  let bars: Bar[];
  let actions: Action[];

  if (scenario === "live") {
    score = live?.score != null ? String(live.score) : "—";
    statusLabel = live ? live.status_label : "불러오는 중…";
    bars = (live?.bars ?? []).map((b) => ({
      key: b.key,
      value: b.has_data ? `${b.score}/${b.max}` : "—",
      name: b.name,
      pct: b.pct,
    }));
    actions = live?.next_actions ?? [];
  } else {
    const data = DEMO_SCENARIOS[scenario];
    score = String(data.score);
    statusLabel = data.statusLabel;
    bars = READINESS_BARS.map((b) => ({ key: b.name, ...b }));
    actions = NEXT_ACTIONS;
  }

  return (
    <div>
      <div className="flex items-center justify-between rounded-xl bg-gradient-to-br from-[#3B5BDB] to-[#5B7CFA] px-[26px] py-[22px] text-white shadow-[0_8px_20px_rgba(59,91,219,.22)]">
        <div className="flex items-baseline gap-[10px]">
          <div>
            <div className="text-[42px] font-extrabold leading-none tracking-[-1px]">
              {score}
              <span className="text-[15px] font-semibold opacity-75"> / 100점</span>
            </div>
            <div className="mt-1 text-xs font-semibold opacity-85">{statusLabel}</div>
          </div>
        </div>
        <div className="flex gap-[18px]">
          {bars.map((b) => (
            <div key={b.key} className="text-center">
              <div className="text-sm font-extrabold">{b.value}</div>
              <div className="mt-[3px] text-[10px] font-semibold opacity-80">{b.name}</div>
              <div className="mx-auto mt-1.5 h-1 w-[46px] overflow-hidden rounded-[3px] bg-white/30">
                <div className="h-full rounded-[3px] bg-white" style={{ width: `${b.pct}%` }} />
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* next actions — sits under the score card */}
      {actions.length > 0 && (
        <div className="-mt-[10px] mb-4 rounded-b-xl bg-blue-lt px-[14px] pb-3 pt-[22px]">
          <div className="mb-[7px] text-[10.5px] font-bold uppercase tracking-[.04em] text-blue">
            다음 조치
          </div>
          {actions.map((a) => (
            <div
              key={a.label}
              className="flex items-center gap-2 py-[3px] text-[11.5px] font-semibold text-slate-700"
            >
              <span className="text-blue">▸</span>
              {a.label}
              <Link
                href={a.href}
                className="ml-auto rounded-[7px] bg-blue-lt px-[9px] py-[3px] text-[10.5px] font-bold text-blue ring-1 ring-blue-md transition hover:bg-blue-md"
              >
                {a.cta}
              </Link>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
