import { PageHeader } from "@/components/common/page-header";
import { CountBoxes } from "@/components/common/count-boxes";
import { VisaExpireTable } from "@/components/visa/visa-tables";

export default function Page() {
  return (
    <>
      <PageHeader
        title="체류기간 만료 임박 명단"
        subtitle="90일 / 60일 / 30일 구간별 분류 · 총 42명"
        breadcrumb={["비자 관리", "만료 임박"]}
      />
      <CountBoxes
        items={[
          { num: 14, label: "90일 이내", tone: "amber" },
          { num: 23, label: "60일 이내", tone: "orange" },
          { num: 5, label: "30일 이내", tone: "red" },
          { num: 805, label: "정상", tone: "slate" },
        ]}
      />
      <VisaExpireTable />
    </>
  );
}
