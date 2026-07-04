import { PageHeader } from "@/components/common/page-header";
import { KpiCard, KpiGrid } from "@/components/common/kpi-card";
import { SectionCard } from "@/components/common/section-card";
import { Pill } from "@/components/common/pill";
import { LineChartMini } from "@/components/common/charts";
import { EvidenceButton } from "@/components/common/evidence-modal";
import { DROPOUT_TREND } from "@/data/dropout";

export default function Page() {
  return (
    <>
      <PageHeader
        title="중도탈락률 추이"
        subtitle="핵심지표 · 학교유형×규모구간 4단계 차등기준"
        breadcrumb={["중도탈락률", "추이 대시보드"]}
        right={
          <>
            <EvidenceButton indicator="중도탈락률" />
            <Pill tone="green">충족</Pill>
          </>
        }
      />

      <KpiGrid cols={3}>
        <KpiCard label="산출값" value="5.2%" valueTone="good" sub="44명 / 847명" />
        <KpiCard label="적용 기준" value="6.5% 미만" valueClassName="text-[19px]" sub="4년제 · 500~1,000명" />
        <KpiCard label="전년比" value="▼0.8%p" valueTone="good" valueClassName="text-[19px]" />
      </KpiGrid>

      <SectionCard title="연도별 추이">
        <LineChartMini data={DROPOUT_TREND} color="var(--green)" unit="%" />
      </SectionCard>
    </>
  );
}
