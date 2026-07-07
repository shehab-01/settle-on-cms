"use client";

import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { Notice } from "@/components/common/notice";
import { EvidenceButton } from "@/components/common/evidence-modal";
import {
  useCertificationSummary,
  IndicatorBadge,
  IndicatorKpis,
} from "@/components/common/indicator-dashboard";
import { cn } from "@/lib/utils";

// "현재 적용" is derived from the live tenant baseline (never hardcoded).
const CRITERIA = [
  {
    type: "4년제 / 대학원대",
    region: "수도권",
    std: "80% 이상",
    match: (s: string, r: string) => s !== "COLLEGE" && r === "METRO",
  },
  {
    type: "4년제 / 대학원대",
    region: "비수도권",
    std: "70% 이상",
    match: (s: string, r: string) => s !== "COLLEGE" && r === "NON_METRO",
  },
  {
    type: "전문대",
    region: "전 지역",
    std: "70% 이상",
    match: (s: string) => s === "COLLEGE",
  },
];

export default function Page() {
  const { summary } = useCertificationSummary();
  const ind = summary?.core.tuition ?? null;
  const ctx = summary?.tenant_context;

  return (
    <>
      <PageHeader
        title="등록금부담률 대시보드"
        subtitle="학교유형 × 지역(수도권/비수도권) 차등기준"
        breadcrumb={["등록금부담률", "대시보드"]}
        right={
          <>
            <EvidenceButton indicator="등록금부담률" />
            <IndicatorBadge ind={ind} />
          </>
        }
      />

      <IndicatorKpis
        ind={ind}
        valueSub="외국인/내국인 1인당 실부담 등록금 비교"
      />

      <SectionCard title="학교유형 × 지역 기준표">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-xs">
            <thead>
              <tr>
                {["학교유형", "지역", "기준"].map((h) => (
                  <th
                    key={h}
                    className="whitespace-nowrap border-b border-slate-200 pb-[9px] pr-[10px] text-left text-[10.5px] font-bold uppercase tracking-[.04em] text-slate-400"
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {CRITERIA.map((row, i) => {
                const current = ctx ? row.match(ctx.school_type, ctx.region) : false;
                return (
                  <tr
                    key={i}
                    className={cn(
                      "[&>td]:border-b [&>td]:border-slate-100 [&>td]:py-[10px] [&>td]:pr-[10px] [&>td]:text-slate-600 last:[&>td]:border-b-0",
                      current && "bg-blue-lt [&>td]:font-bold [&>td]:text-blue",
                    )}
                  >
                    <td>{row.type}</td>
                    <td>{row.region}</td>
                    <td>
                      {row.std}
                      {current && " ← 현재 적용"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <Notice tone="info">
          실부담 등록금 = 등록금 납입총액 − 장학금 수혜총액. 장학금을 과다 수혜한 학생이 많을수록 분자가
          줄어 이 비율이 낮아집니다. 등록금 미납자는 산정대상에서 제외되어 이 지표에 직접 영향을 주지
          않으므로 명단에서 제외했습니다.
        </Notice>
      </SectionCard>
    </>
  );
}
