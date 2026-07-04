import { PageHeader } from "@/components/common/page-header";
import { HistDocsTable } from "@/components/history/history-tables";

export default function Page() {
  return (
    <>
      <PageHeader
        title="교육부 제출자료 현황"
        subtitle="2026년 모니터링 기준 · 총 8건 중 6건 작성 완료"
        breadcrumb={["인증이력", "제출자료"]}
      />
      <HistDocsTable />
    </>
  );
}
