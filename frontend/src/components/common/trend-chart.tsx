"use client";

import { LineChartMini } from "@/components/common/charts";
import { TenantLink } from "@/components/common/tenant-link";
import type { TrendPoint } from "@/lib/api/indicators";

/**
 * Renders an indicator's live year-over-year trend, or a prompt to import
 * history when there aren't enough points yet (a new tenant only has the
 * current year until past years are imported on 종합 판정 › 지난 연도 결과 입력).
 */
export function TrendChartOrEmpty({
  points,
  color,
  unit = "%",
}: {
  points: TrendPoint[] | undefined;
  color: string;
  unit?: string;
}) {
  const data = (points ?? [])
    .filter((p) => p.value != null)
    .map((p) => ({ label: p.label, value: p.value as number }));

  if (data.length < 2) {
    return (
      <div className="py-10 text-center text-xs text-slate-400">
        연도별 이력이 없습니다.{" "}
        <TenantLink
          href="/dashboard/indicators#past-results"
          className="font-semibold text-blue hover:underline"
        >
          지난 연도 결과 입력
        </TenantLink>{" "}
        후 추이가 표시됩니다.
      </div>
    );
  }
  return <LineChartMini data={data} color={color} unit={unit} />;
}
