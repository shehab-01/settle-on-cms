import { PageHeader } from "@/components/common/page-header";
import { LaweduListTable } from "@/components/law-education/law-list-table";

export default function Page() {
  return (
    <>
      <PageHeader
        title="미이수 학생 명단"
        subtitle="법령교육 대상 (기준일 재학) 중 소명 후 미이수 · 전체 인원은 표 아래에 표시"
        breadcrumb={["한국법령이수율", "명단 조회"]}
      />
      <LaweduListTable />
    </>
  );
}
