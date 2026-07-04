import { PageHeader } from "@/components/common/page-header";
import { KpiCard, KpiGrid } from "@/components/common/kpi-card";
import { SectionCard } from "@/components/common/section-card";
import { BarChartMini } from "@/components/common/charts";
import { VISA_FLOW } from "@/data/visa";

const unit = (n: number) => (
  <>
    {n}
    <span className="text-[13px] font-semibold text-slate-400"> 명</span>
  </>
);

export default function Page() {
  return (
    <>
      <PageHeader
        title="비자유형 분포 대시보드"
        subtitle="D-2, D-10, E-7, F-2 등 전환 흐름 모니터링"
        breadcrumb={["비자 관리", "대시보드"]}
      />
      <KpiGrid cols={4}>
        <KpiCard label="D-2 (학위과정)" value={unit(793)} />
        <KpiCard label="D-10 (구직)" value={unit(31)} />
        <KpiCard label="E-7 (취업)" value={unit(14)} />
        <KpiCard label="F-2 / 기타" value={unit(9)} />
      </KpiGrid>
      <SectionCard title="비자 전환 흐름">
        <BarChartMini data={VISA_FLOW} color="var(--blue)" />
      </SectionCard>
    </>
  );
}
