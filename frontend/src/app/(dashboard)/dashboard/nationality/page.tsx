import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { LineChartMini } from "@/components/common/charts";
import { MeterRow } from "@/components/common/meter-row";
import { NATION_DIST, NATION_TREND } from "@/data/nation";

export default function Page() {
  return (
    <>
      <PageHeader
        title="국적별 분포 대시보드"
        subtitle="전체 23개국 · 상위 4개국 86% 비중"
        breadcrumb={["국적별 현황", "분포 대시보드"]}
      />
      <SectionCard title="국적별 연도 추이" className="mb-4">
        <LineChartMini data={NATION_TREND} color="var(--purple)" unit="개국" />
      </SectionCard>
      <SectionCard title="국적별 현황">
        {NATION_DIST.map((d) => (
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
