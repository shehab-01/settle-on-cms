"use client";

import { PageHeader } from "@/components/common/page-header";
import { KpiCard, KpiGrid } from "@/components/common/kpi-card";
import { SectionCard } from "@/components/common/section-card";
import { Pill } from "@/components/common/pill";
import { EvidenceButton } from "@/components/common/evidence-modal";
import {
  useCertificationSummary,
  useIndicatorTrends,
  LanguageKpis,
} from "@/components/common/indicator-dashboard";
import { TrendChartOrEmpty } from "@/components/common/trend-chart";

const REQ = [
  { group: "신입생", four: "TOPIK 3급 이상", two: "TOPIK 2급 이상" },
  { group: "재학생", four: "TOPIK 4급 이상", two: "TOPIK 3급 이상" },
];

export default function Page() {
  const { summary } = useCertificationSummary();
  const trends = useIndicatorTrends();
  const lang = summary?.core.language;

  const badge =
    lang == null ? (
      <Pill tone="slate">데이터 없음</Pill>
    ) : lang.passed ? (
      <Pill tone="green">충족</Pill>
    ) : (
      <Pill tone="red">미달</Pill>
    );

  return (
    <>
      <PageHeader
        title="공인언어능력 대시보드"
        subtitle="학교유형별 TOPIK 급수 차등 · 신입/재학 구분"
        breadcrumb={["공인언어능력", "대시보드"]}
        right={
          <>
            <EvidenceButton indicator="공인언어능력" />
            {badge}
          </>
        }
      />

      <LanguageKpis
        langNew={lang?.new ?? null}
        langEnrolled={lang?.enrolled ?? null}
      />

      <SectionCard title="학교유형별 요구 등급">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-xs">
            <thead>
              <tr>
                {["구분", "4년제 / 대학원 / 대학원대학", "전문대 / 예체능"].map((h) => (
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
              {REQ.map((r) => (
                <tr
                  key={r.group}
                  className="[&>td]:border-b [&>td]:border-slate-100 [&>td]:py-[10px] [&>td]:pr-[10px] [&>td]:font-medium [&>td]:text-slate-600 last:[&>td]:border-b-0"
                >
                  <td>{r.group}</td>
                  <td>{r.four}</td>
                  <td>{r.two}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>

      <SectionCard title="연도별 충족률 추이">
        <TrendChartOrEmpty points={trends?.["LANGUAGE_NEW"]} color="var(--amber)" />
      </SectionCard>
    </>
  );
}
