import { PageHeader } from "@/components/common/page-header";
import { IllegalRiskTable } from "@/components/illegal-stay/risk-table";

export default function Page() {
  return (
    <>
      <PageHeader
        title="불법체류 위험군 명단"
        subtitle="불법체류 확인 (양식 5) · 체류기간 경과 · 60일 이내 만료 재적 학생 · 전체 인원은 표 아래에 표시"
        breadcrumb={["불법체류율", "위험군 명단"]}
      />
      <IllegalRiskTable />
    </>
  );
}
