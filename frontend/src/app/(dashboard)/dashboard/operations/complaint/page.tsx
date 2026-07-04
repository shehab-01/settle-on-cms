import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import { OPS_COMPLAINT } from "@/data/ops";

export default function Page() {
  return (
    <>
      <PageHeader title="민원 처리 이력" breadcrumb={["운영센터", "민원 이력"]} />
      <SimpleTable
        columns={["접수일", "학번", "유형", "처리상태"]}
        rows={OPS_COMPLAINT.map((r) => [
          r.date, r.id, r.type,
          <Pill key={r.date} tone={r.status.tone}>{r.status.label}</Pill>,
        ])}
      />
    </>
  );
}
