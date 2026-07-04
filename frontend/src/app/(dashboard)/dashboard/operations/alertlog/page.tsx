import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import { OPS_ALERTLOG } from "@/data/ops";

export default function Page() {
  return (
    <>
      <PageHeader
        title="알림발송 통합 이력"
        subtitle="지표 전체 발송 이력 조회"
        breadcrumb={["운영센터", "알림발송 이력"]}
      />
      <SimpleTable
        columns={["발송일시", "지표", "대상", "인원", "상태"]}
        rows={OPS_ALERTLOG.map((r) => [
          r.datetime, r.indicator, r.target, r.count,
          <Pill key={r.datetime} tone={r.status.tone}>{r.status.label}</Pill>,
        ])}
      />
    </>
  );
}
