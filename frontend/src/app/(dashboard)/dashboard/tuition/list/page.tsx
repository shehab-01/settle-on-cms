import { PageHeader } from "@/components/common/page-header";
import { TuitionListTable } from "@/components/tuition/tuition-list-table";

export default function Page() {
  return (
    <>
      <PageHeader
        title="장학금 과다수혜자 명단"
        subtitle="등록금 부담률에 반영된 학기 중 실부담률 30% 미만 (고지액 − 반영 장학금) ÷ 고지액 · 전체 건수는 표 아래에 표시"
        breadcrumb={["등록금부담률", "명단 조회"]}
      />
      <TuitionListTable />
    </>
  );
}
