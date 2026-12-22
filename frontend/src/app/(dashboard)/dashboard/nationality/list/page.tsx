import { PageHeader } from "@/components/common/page-header";
import { NationListTable } from "@/components/nation/nation-list-table";

export default function Page() {
  return (
    <>
      <PageHeader
        title="국적별 학생 명단"
        subtitle="업로드된 학생 명단 기준 · 전체 인원은 표 아래에 표시"
        breadcrumb={["국적별 현황", "명단 조회"]}
      />
      <NationListTable />
    </>
  );
}
