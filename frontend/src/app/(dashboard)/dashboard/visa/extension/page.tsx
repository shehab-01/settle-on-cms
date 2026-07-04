import { PageHeader } from "@/components/common/page-header";
import { KpiCard, KpiGrid } from "@/components/common/kpi-card";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import { VISA_EXTENSION } from "@/data/visa";

const unit = (n: number) => (
  <>
    {n}
    <span className="text-[13px] font-semibold text-slate-400"> 명</span>
  </>
);

export default function Page() {
  return (
    <>
      <PageHeader title="체류기간 연장 신청 현황" breadcrumb={["비자 관리", "체류연장 신청현황"]} />
      <KpiGrid cols={3}>
        <KpiCard label="신청 완료" value={unit(31)} valueTone="good" />
        <KpiCard label="심사 중" value={unit(9)} valueTone="warn" />
        <KpiCard label="미신청 (만료임박)" value={unit(5)} valueTone="bad" />
      </KpiGrid>
      <SimpleTable
        columns={["학번", "이름", "비자유형", "만료일", "연장신청일", "처리상태"]}
        rows={VISA_EXTENSION.map((r) => [
          r.id, r.name, r.visa, r.expDate, r.applyDate,
          <Pill key={r.id} tone={r.status.tone}>{r.status.label}</Pill>,
        ])}
      />
    </>
  );
}
