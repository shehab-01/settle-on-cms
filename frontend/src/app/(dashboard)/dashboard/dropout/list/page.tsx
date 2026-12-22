import { PageHeader } from "@/components/common/page-header";
import { DropoutListTable } from "@/components/dropout/dropout-tables";

export default function Page() {
  return (
    <>
      <PageHeader
        title="중도탈락 학생 명단"
        subtitle="2025.3.1. ~ 2026.2.28. 자퇴·제적 학생 (학생 기본정보 기준, 중도탈락률과 같은 명단) · 전체 인원은 표 아래에 표시"
        breadcrumb={["중도탈락률", "탈락 학생 명단"]}
      />
      <DropoutListTable />
    </>
  );
}
