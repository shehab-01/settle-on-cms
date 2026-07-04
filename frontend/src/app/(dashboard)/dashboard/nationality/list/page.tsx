import { PageHeader } from "@/components/common/page-header";
import { NationListTable } from "@/components/nation/nation-list-table";

export default function Page() {
  return (
    <>
      <PageHeader
        title="국적별 학생 명단"
        subtitle="전체 847명 · 검색 결과 우선 표시"
        breadcrumb={["국적별 현황", "명단 조회"]}
      />
      <NationListTable />
    </>
  );
}
