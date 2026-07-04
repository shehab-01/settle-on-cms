import { PageHeader } from "@/components/common/page-header";
import { Notice } from "@/components/common/notice";
import { StudentsTable } from "@/components/student/students-table";

export default function Page() {
  return (
    <>
      <PageHeader
        title="전체 학생 명단"
        subtitle="전체 재적 외국인학생 847명 · 위험점수를 클릭하면 산정 근거를 확인할 수 있습니다"
      />
      <StudentsTable />
      <Notice tone="info">
        전체 847명 중 일부만 표시됩니다. 정확한 학생을 찾으려면 위 검색·필터를 이용하세요.
      </Notice>
    </>
  );
}
