"use client";

import { SectionCard } from "@/components/common/section-card";
import { BarChartMini, LineChartMini } from "@/components/common/charts";
import { VISA_DIST, NATION_DIST, DROPOUT_TREND } from "@/data/home";

export function HomeCharts() {
  return (
    <div className="mt-1 grid grid-cols-1 gap-4 lg:grid-cols-3">
      <SectionCard title="비자유형 분포">
        <BarChartMini data={VISA_DIST} color="var(--blue)" />
      </SectionCard>
      <SectionCard title="국적별 분포">
        <BarChartMini data={NATION_DIST} color="var(--purple)" />
      </SectionCard>
      <SectionCard title="중도탈락률 추이">
        <LineChartMini
          data={DROPOUT_TREND}
          color="var(--green)"
          unit="%"
        />
      </SectionCard>
    </div>
  );
}
