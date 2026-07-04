import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { OPS_AUDIT } from "@/data/ops";

export default function Page() {
  return (
    <>
      <PageHeader
        title="감사로그"
        subtitle="INSERT 전용 · 수정·삭제 불가 · 보존기간 최소 3년"
        breadcrumb={["운영센터", "감사로그"]}
      />
      <SimpleTable
        columns={["일시", "수행자", "행위", "대상"]}
        rows={OPS_AUDIT.map((r) => [r.datetime, r.actor, r.action, r.target])}
      />
    </>
  );
}
