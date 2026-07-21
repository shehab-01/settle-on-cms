"use client";

import * as React from "react";

import { getTenantConfig } from "@/lib/api/tenant";
import { useHomeSummary, type HomeReadinessBar } from "@/lib/api/home";

function barValue(bars: HomeReadinessBar[] | undefined, key: string): string {
  const b = bars?.find((x) => x.key === key);
  if (!b || !b.has_data) return "—";
  return b.value_label ?? `${b.score}/${b.max}`;
}

/**
 * 인증지표 KPI — 4 cards, all real: enrollment (/tenant/config), 충족 지표 수
 * (/home/summary bars), 불법체류율 + 언어능력 (bar value labels). No month-over-month
 * deltas (no snapshot history stored).
 */
export function KpiCards() {
  const live = useHomeSummary();
  const [enrollment, setEnrollment] = React.useState<number | null>(null);

  React.useEffect(() => {
    getTenantConfig()
      .then((c) => setEnrollment(c.enrollment_count))
      .catch(() => {});
  }, []);

  const passed = (live?.bars ?? []).filter((b) => b.passed === true).length;
  const total = live?.bars?.length ?? 5;
  const langBar = live?.bars?.find((b) => b.key === "LANGUAGE");
  const langVal = langBar?.has_data ? `${langBar.score}/${langBar.max}` : "—";

  const kpis = [
    { label: "재적 유학생", value: enrollment != null ? enrollment.toLocaleString() : "—", sub: "명" },
    { label: "정량지표 충족", value: live ? `${passed}/${total}` : "—", sub: "지표 충족" },
    { label: "불법체류율", value: barValue(live?.bars, "ILLEGAL_STAY"), sub: "필수지표" },
    { label: "언어능력", value: langVal, sub: "공인언어 점수" },
  ];

  return (
    <div className="grid grid-cols-2 gap-3.5 lg:grid-cols-4">
      {kpis.map((k) => (
        <div key={k.label} className="rounded-xl border border-slate-200 bg-white px-5 py-[18px]">
          <div className="mb-2 text-[11.5px] font-semibold uppercase tracking-[.04em] text-slate-500">
            {k.label}
          </div>
          <div className="text-[24px] font-extrabold leading-none tracking-tight text-slate-900">
            {k.value}
          </div>
          <div className="mt-1.5 text-[11px] font-medium text-slate-400">{k.sub}</div>
        </div>
      ))}
    </div>
  );
}
