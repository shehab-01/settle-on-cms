import { PageHeader } from "@/components/common/page-header";
import { Notice } from "@/components/common/notice";
import { VisaListTable } from "@/components/visa/visa-tables";

export default function Page() {
  return (
    <>
      <PageHeader
        title="비자유형별 학생 명단"
        subtitle="전체 847명 · 검색 결과 우선 표시"
        breadcrumb={["비자 관리", "명단 조회"]}
      />
      <VisaListTable />
      <Notice tone="info">
        전체 847명 중 일부만 표시됩니다. 정확한 학생을 찾으려면 위 검색·필터를 이용하세요.
      </Notice>
    </>
  );
}
