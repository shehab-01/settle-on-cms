"use client";

import * as React from "react";

import { TRACK_LABEL } from "@/components/ieqas/format";
import { getMissing, getVerdict, type Verdict } from "@/lib/api/ieqas";
import { getTenantConfig } from "@/lib/api/tenant";

function coreCount(v: Verdict): { value: string; sub: string } {
  const c = v.detail.counts;
  if (v.track === "monitoring") return { value: `${c.good}/${c.of}`, sub: `핵심 지표 충족 (${c.required}개 이상 필요)` };
  if (v.track === "survey") return { value: `${c.poor}/${c.of}`, sub: `핵심 지표 부실 (${c.threshold}개 이상이면 지정)` };
  const areas = v.detail.areas ?? [];
  return { value: `${areas.filter((a) => a.status === "met").length}/${areas.length}`, sub: "평가영역 2/3 충족" };
}

/**
 * 인증지표 KPI from the v2.3 results: 재적 유학생 (settings, else the roster), 핵심 지표 for the school's
 * track, 소명 증빙 대기 and 미입력 items. No scores (removed by WO v2.3).
 */
export function KpiCards() {
  const [verdict, setVerdict] = React.useState<Verdict | null>(null);
  const [enrolled, setEnrolled] = React.useState<number | null>(null);
  const [missing, setMissing] = React.useState<number | null>(null);

  React.useEffect(() => {
    getVerdict().then(setVerdict).catch(() => undefined);
    getTenantConfig()
      .then((c) => setEnrolled(c.enrolled_foreign_count ?? c.student_count))
      .catch(() => undefined);
    getMissing()
      .then((m) => setMissing(m.count))
      .catch(() => undefined);
  }, []);

  const core = verdict ? coreCount(verdict) : null;
  const kpis = [
    { label: "재적 유학생", value: enrolled != null ? enrolled.toLocaleString("ko-KR") : "—", sub: "명" },
    {
      label: verdict ? `${TRACK_LABEL[verdict.track]} 트랙` : "트랙 판정",
      value: core?.value ?? "—",
      sub: core?.sub ?? "핵심 지표",
    },
    { label: "소명 증빙 대기", value: verdict ? String(verdict.detail.claims?.pending ?? 0) : "—", sub: "건 · 증빙 확인 전" },
    { label: "미입력", value: missing != null ? String(missing) : "—", sub: "항목 · 지표 확정 불가 원인" },
  ];

  return (
    <div className="grid grid-cols-2 gap-3.5 lg:grid-cols-4">
      {kpis.map((k) => (
        <div key={k.label} className="rounded-xl border border-slate-200 bg-white px-5 py-[18px]">
          <div className="mb-2 text-[11.5px] font-semibold uppercase tracking-[.04em] text-slate-500">{k.label}</div>
          <div className="text-[24px] font-extrabold leading-none tracking-tight text-slate-900">{k.value}</div>
          <div className="mt-1.5 text-[11px] font-medium text-slate-400">{k.sub}</div>
        </div>
      ))}
    </div>
  );
}
