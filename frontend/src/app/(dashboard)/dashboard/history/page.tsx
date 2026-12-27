"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { Pill, type PillTone } from "@/components/common/pill";
import { getIndicatorHistoryYears, type HistYearRow } from "@/lib/api/indicators";

export default function Page() {
  const [years, setYears] = React.useState<HistYearRow[] | null>(null);

  React.useEffect(() => {
    getIndicatorHistoryYears()
      .then(setYears)
      .catch(() => setYears([]));
  }, []);

  return (
    <>
      <PageHeader
        title="연도별 인증·모니터링 결과"
        subtitle="지표 산출값 기준 연도별 정량지표 충족 현황"
        breadcrumb={["인증이력", "연도별 결과"]}
      />

      {years !== null && years.length === 0 && (
        <div className="rounded-xl border border-dashed border-slate-200 bg-white px-6 py-12 text-center text-xs text-slate-400">
          연도별 결과가 없습니다. 지난 연도 결과를 입력하거나 자료를 업로드하면 표시됩니다.
        </div>
      )}

      {(years ?? []).map((y) => (
        <div
          key={y.year}
          className="mb-2.5 flex items-center gap-4 rounded-xl border border-slate-100 bg-white px-[18px] py-4"
        >
          <div className="w-16 shrink-0 text-xl font-extrabold text-slate-800">{y.year}</div>
          <div className="flex-1">
            <div className="text-[12.5px] font-bold text-slate-800">{y.title}</div>
            <div className="mt-[3px] text-[11px] font-medium text-slate-400">{y.sub}</div>
          </div>
          <Pill tone={y.badge_tone as PillTone}>{y.badge_label}</Pill>
        </div>
      ))}
    </>
  );
}
