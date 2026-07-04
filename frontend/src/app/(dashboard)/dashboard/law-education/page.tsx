import { PageHeader } from "@/components/common/page-header";
import { KpiCard, KpiGrid } from "@/components/common/kpi-card";
import { Pill } from "@/components/common/pill";
import { EvidenceButton } from "@/components/common/evidence-modal";

export default function Page() {
  return (
    <>
      <PageHeader
        title="한국법령이수율 대시보드"
        subtitle="연 1회 이상 / 60% 이상 (인증유지)"
        breadcrumb={["한국법령이수율", "대시보드"]}
        right={
          <>
            <EvidenceButton indicator="한국법령이수율" />
            <Pill tone="green">충족</Pill>
          </>
        }
      />

      <KpiGrid cols={3}>
        <KpiCard label="이수율" value="72%" valueTone="good" sub="610명 / 847명" />
        <KpiCard label="적용 기준" value="60% 이상" valueClassName="text-[19px]" />
        <KpiCard label="실시 횟수" value="연 2회" valueClassName="text-[19px]" />
      </KpiGrid>
    </>
  );
}
