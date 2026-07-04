import { PageHeader } from "@/components/common/page-header";
import { LaweduListTable } from "@/components/law-education/law-list-table";

export default function Page() {
  return (
    <>
      <PageHeader
        title="미이수 학생 명단"
        subtitle="총 237명"
        breadcrumb={["한국법령이수율", "명단 조회"]}
      />
      <LaweduListTable />
    </>
  );
}
