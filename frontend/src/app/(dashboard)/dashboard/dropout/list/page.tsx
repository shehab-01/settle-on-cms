import { PageHeader } from "@/components/common/page-header";
import { DropoutListTable } from "@/components/dropout/dropout-tables";

export default function Page() {
  return (
    <>
      <PageHeader
        title="중도탈락 학생 명단"
        subtitle="2025.3.1. ~ 2026.2.28. 기간 기준 · 총 44명"
        breadcrumb={["중도탈락률", "탈락 학생 명단"]}
      />
      <DropoutListTable />
    </>
  );
}
