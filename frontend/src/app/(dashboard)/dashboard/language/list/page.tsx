import { PageHeader } from "@/components/common/page-header";
import { LangListTable } from "@/components/language/lang-list-table";

export default function Page() {
  return (
    <>
      <PageHeader
        title="언어능력 미달 학생 명단"
        subtitle="신입 + 재학 합산 · 전체 인원은 표 아래에 표시"
        breadcrumb={["공인언어능력", "명단 조회"]}
      />
      <LangListTable />
    </>
  );
}
