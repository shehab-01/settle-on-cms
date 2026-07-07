"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { LineChartMini } from "@/components/common/charts";
import { MeterRow } from "@/components/common/meter-row";
import { NATION_TREND, getNationSummary, type NationSummary } from "@/data/nation";

const COLORS = ["var(--blue)", "var(--green)", "var(--orange)", "var(--purple)"];
const OTHER_COLOR = "var(--slate-400)";
const TOP = 4;

type Bar = { label: string; pct: number; color: string; valueColor?: string };

function buildBars(summary: NationSummary): Bar[] {
  const bars: Bar[] = summary.by_nation
    .slice(0, TOP)
    .map((n, i) => ({ label: n.nation, pct: n.pct, color: COLORS[i % COLORS.length] }));
  const rest = summary.by_nation.slice(TOP);
  if (rest.length > 0) {
    const pct = rest.reduce((a, n) => a + n.pct, 0);
    bars.push({
      label: `기타 ${rest.length}개국`,
      pct,
      color: OTHER_COLOR,
      valueColor: "var(--slate-500)",
    });
  }
  return bars;
}

export default function Page() {
  const [summary, setSummary] = React.useState<NationSummary | null>(null);

  React.useEffect(() => {
    getNationSummary().then(setSummary).catch(() => {});
  }, []);

  const bars = summary ? buildBars(summary) : [];
  const topShare = summary
    ? summary.by_nation.slice(0, TOP).reduce((a, n) => a + n.pct, 0)
    : 0;

  return (
    <>
      <PageHeader
        title="국적별 분포 대시보드"
        subtitle={
          summary
            ? `전체 ${summary.distinct_countries}개국 · 상위 ${Math.min(
                TOP,
                summary.by_nation.length,
              )}개국 ${topShare}% 비중`
            : "국적별 분포 집계"
        }
        breadcrumb={["국적별 현황", "분포 대시보드"]}
      />
      <SectionCard title="국적별 연도 추이" className="mb-4">
        <LineChartMini data={NATION_TREND} color="var(--purple)" unit="개국" />
      </SectionCard>
      <SectionCard title="국적별 현황">
        {bars.map((d) => (
          <MeterRow
            key={d.label}
            label={d.label}
            pct={d.pct}
            value={`${d.pct}%`}
            color={d.color}
            valueColor={d.valueColor}
          />
        ))}
      </SectionCard>
    </>
  );
}
