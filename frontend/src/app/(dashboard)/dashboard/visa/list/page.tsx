import { PageHeader } from "@/components/common/page-header";
import { Notice } from "@/components/common/notice";
import { VisaListTable } from "@/components/visa/visa-tables";

export default function Page() {
  return (
    <>
      <PageHeader
        title="비자유형별 학생 명단"
        subtitle="업로드된 비자정보 기준 · 체류만료일 순"
        breadcrumb={["비자 관리", "명단 조회"]}
      />
      <VisaListTable />
      <Notice tone="info">
        목록은 나눠서 표시됩니다 (전체 인원은 표 아래). 특정 학생은 위 검색·필터로 찾으세요.
      </Notice>
    </>
  );
}
