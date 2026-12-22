"use client";

import * as React from "react";

import { SectionCard } from "@/components/common/section-card";
import { BarChartMini, LineChartMini } from "@/components/common/charts";
import { getVisaSummary } from "@/data/visa";
import { getNationSummary } from "@/data/nation";
import { getIndicatorTrends } from "@/lib/api/indicators";

type Point = { label: string; value: number };
const NATION_TOP = 5;

export function HomeCharts() {
  const [visa, setVisa] = React.useState<Point[]>([]);
  const [nation, setNation] = React.useState<Point[]>([]);
  const [dropout, setDropout] = React.useState<Point[]>([]);

  React.useEffect(() => {
    getVisaSummary()
      .then((s) => setVisa(s.by_type.map((t) => ({ label: t.type, value: t.count }))))
      .catch(() => {});
    getNationSummary()
      .then((s) => {
        const top: Point[] = s.by_nation
          .slice(0, NATION_TOP)
          .map((n) => ({ label: n.nation, value: n.count }));
        const rest = s.by_nation.slice(NATION_TOP).reduce((a, n) => a + n.count, 0);
        if (rest > 0) top.push({ label: "기타", value: rest });
        setNation(top);
      })
      .catch(() => {});
    // real per-year dropout series (past years via history import + current recalc)
    getIndicatorTrends()
      .then((t) =>
        setDropout(
          (t.DROPOUT_RATE ?? [])
            .filter((p) => p.value != null)
            .map((p) => ({ label: p.label, value: p.value as number })),
        ),
      )
      .catch(() => {});
  }, []);

  return (
    <div className="mt-1 grid grid-cols-1 gap-4 lg:grid-cols-3">
      <SectionCard title="비자유형 분포 (재적)">
        <BarChartMini data={visa} color="var(--blue)" />
      </SectionCard>
      <SectionCard title="국적별 분포 (재적)">
        <BarChartMini data={nation} color="var(--purple)" tickChars={3} />
      </SectionCard>
      <SectionCard title="중도탈락률 추이">
        <LineChartMini data={dropout} color="var(--green)" unit="%" />
      </SectionCard>
    </div>
  );
}
