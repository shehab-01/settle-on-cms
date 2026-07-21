"use client";

import { useUIStore } from "@/stores/ui-store";
import { NEXT_ACTIONS } from "@/data/home";
import { useHomeSummary } from "@/lib/api/home";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { EmptyState } from "@/components/common/empty-state";

/**
 * Priority Alert — the actionable readiness gaps from /home/summary.next_actions
 * (TOPIK 미충족 N명, 법령 미이수 N명, 체류만료 N명, 제출자료 N건). Each row carries
 * a real cta + deep link. Demo presets fall back to the sample actions.
 */
export function PriorityAlerts() {
  const scenario = useUIStore((s) => s.demoScenario);
  const live = useHomeSummary();

  const actions = scenario === "live" ? (live?.next_actions ?? []) : NEXT_ACTIONS;

  if (scenario === "live" && live && actions.length === 0) {
    return (
      <EmptyState
        title="처리할 우선 조치가 없습니다"
        sub="모든 지표가 기준을 충족하고 있습니다."
      />
    );
  }

  return (
    <div className="overflow-hidden rounded-xl border border-slate-100 bg-white shadow-[0_1px_2px_rgba(16,24,40,.05)]">
      {actions.length === 0 ? (
        <div className="px-[18px] py-4 text-[11.5px] font-semibold text-slate-400">
          불러오는 중…
        </div>
      ) : (
        actions.map((a, i) => (
          <Link
            key={`${a.label}-${i}`}
            href={a.href}
            className="flex items-center gap-2.5 border-b border-slate-100 px-[18px] py-3 last:border-none hover:bg-slate-50"
          >
            <span className="size-2 shrink-0 rounded-full bg-red" />
            <span className="flex-1 text-[12px] font-semibold text-slate-700">{a.label}</span>
            <span className="shrink-0 text-[11px] font-bold text-blue">{a.cta} →</span>
          </Link>
        ))
      )}
    </div>
  );
}
