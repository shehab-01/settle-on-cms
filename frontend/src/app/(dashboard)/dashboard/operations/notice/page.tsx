import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import { OPS_NOTICE } from "@/data/ops";

export default function Page() {
  return (
    <>
      <PageHeader title="공지사항 관리" breadcrumb={["운영센터", "공지사항"]} />
      <SimpleTable
        columns={["등록일", "제목", "대상", "상태"]}
        rows={OPS_NOTICE.map((r) => [
          r.date, r.title, r.target,
          <Pill key={r.date} tone={r.status.tone}>{r.status.label}</Pill>,
        ])}
      />
    </>
  );
}
