"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { KpiCard, KpiGrid } from "@/components/common/kpi-card";
import { SectionCard } from "@/components/common/section-card";
import { BarChartMini } from "@/components/common/charts";
import { getVisaFlow, getVisaSummary } from "@/data/visa";

const unit = (n: number) => (
  <>
    {n}
    <span className="text-[13px] font-semibold text-slate-400"> 명</span>
  </>
);

const KNOWN = ["D-2", "D-10", "E-7"];

/** The card a visa type counts in: its family (D-2-2 → D-2, D-10-1 → D-10), else 기타. */
function family(type: string): string {
  const known = KNOWN.find((k) => type === k || type.startsWith(`${k}-`));
  return known ?? "other";
}

export default function Page() {
  const [counts, setCounts] = React.useState<Record<string, number>>({});
  const [flow, setFlow] = React.useState<{ label: string; value: number }[]>([]);

  React.useEffect(() => {
    getVisaSummary()
      .then((s) => {
        const map: Record<string, number> = {};
        for (const t of s.by_type) {
          const f = family(t.type);
          map[f] = (map[f] ?? 0) + t.count;
        }
        setCounts(map);
      })
      .catch(() => {});
    getVisaFlow().then(setFlow).catch(() => {});
  }, []);

  const other = counts.other ?? 0;

  return (
    <>
      <PageHeader
        title="비자유형 분포 대시보드"
        subtitle="D-2, D-10, E-7, F-2 등 전환 흐름 모니터링"
        breadcrumb={["비자 관리", "대시보드"]}
      />
      <KpiGrid cols={4}>
        <KpiCard label="D-2 (학위과정)" value={unit(counts["D-2"] ?? 0)} />
        <KpiCard label="D-10 (구직)" value={unit(counts["D-10"] ?? 0)} />
        <KpiCard label="E-7 (취업)" value={unit(counts["E-7"] ?? 0)} />
        <KpiCard label="F-2 / 기타" value={unit(other)} />
      </KpiGrid>
      <SectionCard title="비자 전환 흐름">
        {flow.length > 0 ? (
          <BarChartMini data={flow} color="var(--blue)" />
        ) : (
          <div className="py-8 text-center text-xs text-slate-400">
            등록된 비자 변경 예정 건이 없습니다. 비자 변경 예정 메뉴에서 등록하세요.
          </div>
        )}
      </SectionCard>
    </>
  );
}
