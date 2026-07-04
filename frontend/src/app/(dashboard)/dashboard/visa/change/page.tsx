import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import { VISA_CHANGE } from "@/data/visa";

export default function Page() {
  return (
    <>
      <PageHeader
        title="비자 변경 예정 명단"
        subtitle="D-2→D-10, D-10→E-7, D-10→F-2 등 전환 예정 학생"
        breadcrumb={["비자 관리", "비자 변경 예정"]}
      />
      <SimpleTable
        columns={["학번", "이름", "현재 비자", "변경 예정 비자", "예정일", "진행상태"]}
        rows={VISA_CHANGE.map((r) => [
          r.id, r.name, r.cur, r.next, r.date,
          <Pill key={r.id} tone={r.status.tone}>{r.status.label}</Pill>,
        ])}
      />
    </>
  );
}
