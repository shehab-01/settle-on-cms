import { PageHeader } from "@/components/common/page-header";
import { CountBoxes } from "@/components/common/count-boxes";
import { DropoutRiskTable } from "@/components/dropout/dropout-tables";

export default function Page() {
  return (
    <>
      <PageHeader
        title="중도탈락 위험 예측 명단"
        subtitle="출석저조 + 학사경고 + 장기미등록 기준 조기경보 · 총 37명"
        breadcrumb={["중도탈락률", "위험 예측 명단"]}
      />
      <CountBoxes
        items={[
          { num: 7, label: "고위험", tone: "red" },
          { num: 12, label: "중위험", tone: "orange" },
          { num: 18, label: "관찰필요", tone: "amber" },
          { num: 810, label: "정상", tone: "green" },
        ]}
      />
      <DropoutRiskTable />
    </>
  );
}
