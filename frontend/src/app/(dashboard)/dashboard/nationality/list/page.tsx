import { PageHeader } from "@/components/common/page-header";
import { NationListTable } from "@/components/nation/nation-list-table";

export default function Page() {
  return (
    <>
      <PageHeader
        title="국적별 학생 명단"
        subtitle="학생 기본정보 (양식 1) 기준 · 처음에는 재적 학생 (재학·휴학), 학적 필터에서 전체 선택 · 인원은 표 아래에 표시"
        breadcrumb={["국적별 현황", "명단 조회"]}
      />
      <NationListTable />
    </>
  );
}
