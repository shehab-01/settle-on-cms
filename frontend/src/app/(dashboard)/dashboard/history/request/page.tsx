import { PageHeader } from "@/components/common/page-header";
import { HistRequestTable } from "@/components/history/history-tables";

export default function Page() {
  return (
    <>
      <PageHeader title="교육부 보완요청 사항" breadcrumb={["인증이력", "보완요청"]} />
      <HistRequestTable />
    </>
  );
}
