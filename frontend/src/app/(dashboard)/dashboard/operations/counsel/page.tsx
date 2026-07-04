import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { OPS_COUNSEL } from "@/data/ops";

export default function Page() {
  return (
    <>
      <PageHeader title="학생 상담 이력" breadcrumb={["운영센터", "상담 이력"]} />
      <SimpleTable
        columns={["상담일", "학번", "이름", "상담유형", "담당자"]}
        rows={OPS_COUNSEL.map((r) => [r.date, r.id, r.name, r.type, r.staff])}
      />
    </>
  );
}
