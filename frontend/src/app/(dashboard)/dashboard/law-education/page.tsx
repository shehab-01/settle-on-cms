"use client";

import { PageHeader } from "@/components/common/page-header";
import { EvidenceButton } from "@/components/common/evidence-modal";
import {
  useCertificationSummary,
  IndicatorBadge,
  IndicatorKpis,
} from "@/components/common/indicator-dashboard";

export default function Page() {
  const { summary } = useCertificationSummary();
  const ind = summary?.core.law_education ?? null;

  return (
    <>
      <PageHeader
        title="한국법령이수율 대시보드"
        subtitle={
          ind?.threshold_label
            ? `연 1회 이상 / ${ind.threshold_label} 이수`
            : "연 1회 이상 · 필수주제(성폭력·성매매·가정폭력) 포함 교육 이수율"
        }
        breadcrumb={["한국법령이수율", "대시보드"]}
        right={
          <>
            <EvidenceButton indicator="한국법령이수율" />
            <IndicatorBadge ind={ind} />
          </>
        }
      />

      <IndicatorKpis ind={ind} valueLabel="이수율" />
    </>
  );
}
