import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import { VISA_APPOINTMENT } from "@/data/visa";

export default function Page() {
  return (
    <>
      <PageHeader title="출입국·외국인청 방문예약 현황" breadcrumb={["비자 관리", "출입국 예약현황"]} />
      <SimpleTable
        columns={["학번", "이름", "예약 사유", "예약일시", "방문 기관", "상태"]}
        rows={VISA_APPOINTMENT.map((r) => [
          r.id, r.name, r.reason, r.datetime, r.org,
          <Pill key={r.id} tone={r.status.tone}>{r.status.label}</Pill>,
        ])}
      />
    </>
  );
}
