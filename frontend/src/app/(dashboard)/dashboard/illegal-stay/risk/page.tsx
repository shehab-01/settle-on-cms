import { PageHeader } from "@/components/common/page-header";
import { IllegalRiskTable } from "@/components/illegal-stay/risk-table";

export default function Page() {
  return (
    <>
      <PageHeader
        title="불법체류 위험군 명단"
        subtitle="체류만료 임박 및 불법체류 확정 학생 통합 모니터링 · 총 23명"
        breadcrumb={["불법체류율", "위험군 명단"]}
      />
      <IllegalRiskTable />
    </>
  );
}
