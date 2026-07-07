"use client";

import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { EvidenceButton } from "@/components/common/evidence-modal";
import {
  useCertificationSummary,
  useIndicatorTrends,
  IndicatorBadge,
  IndicatorKpis,
} from "@/components/common/indicator-dashboard";
import { TrendChartOrEmpty } from "@/components/common/trend-chart";

export default function Page() {
  const { summary } = useCertificationSummary();
  const trends = useIndicatorTrends();
  const ind = summary?.core.dropout ?? null;

  return (
    <>
      <PageHeader
        title="중도탈락률 추이"
        subtitle="핵심지표 · 학교유형×규모구간 4단계 차등기준"
        breadcrumb={["중도탈락률", "추이 대시보드"]}
        right={
          <>
            <EvidenceButton indicator="중도탈락률" />
            <IndicatorBadge ind={ind} />
          </>
        }
      />

      <IndicatorKpis ind={ind} />

      <SectionCard title="연도별 추이">
        <TrendChartOrEmpty points={trends?.["DROPOUT_RATE"]} color="var(--green)" />
      </SectionCard>
    </>
  );
}
