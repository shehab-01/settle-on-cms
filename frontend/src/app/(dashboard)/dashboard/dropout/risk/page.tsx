"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { CountBoxes } from "@/components/common/count-boxes";
import { DropoutRiskTable } from "@/components/dropout/dropout-tables";
import { getDropoutRiskSummary, type DropoutRiskSummary } from "@/lib/api/dropout";

export default function Page() {
  const [summary, setSummary] = React.useState<DropoutRiskSummary | null>(null);
  React.useEffect(() => {
    getDropoutRiskSummary().then(setSummary).catch(() => {});
  }, []);
  const n = (v: number | undefined) => (v === undefined ? "–" : v);

  return (
    <>
      <PageHeader
        title="중도탈락 위험 예측 명단"
        subtitle="재학생 출석률 (양식 4) 기준 조기경보: 60% 미만 고위험 · 75% 미만 중위험 · 85% 미만 관찰필요"
        breadcrumb={["중도탈락률", "위험 예측 명단"]}
      />
      <CountBoxes
        items={[
          { num: n(summary?.high), label: "고위험", tone: "red" },
          { num: n(summary?.mid), label: "중위험", tone: "orange" },
          { num: n(summary?.watch), label: "관찰필요", tone: "amber" },
          { num: n(summary?.normal), label: "정상", tone: "green" },
        ]}
      />
      <DropoutRiskTable />
    </>
  );
}
