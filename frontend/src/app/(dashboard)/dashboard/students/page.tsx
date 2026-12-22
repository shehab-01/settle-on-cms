import { PageHeader } from "@/components/common/page-header";
import { Notice } from "@/components/common/notice";
import { StudentsTable } from "@/components/student/students-table";

export default function Page() {
  return (
    <>
      <PageHeader
        title="전체 학생 명단"
        subtitle="업로드된 재적 외국인학생 · 위험점수를 클릭하면 산정 근거를 확인할 수 있습니다"
      />
      <StudentsTable />
      <Notice tone="info">
        목록은 나눠서 표시됩니다 (전체 인원은 표 아래). 특정 학생은 위 검색·필터로 찾으세요.
      </Notice>
    </>
  );
}
