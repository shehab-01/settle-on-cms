"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { CountBoxes } from "@/components/common/count-boxes";
import { VisaExpireTable } from "@/components/visa/visa-tables";
import { getVisaExpireList } from "@/data/visa";

type Bands = { expired: number; d30: number; d60: number; d90: number };

export default function Page() {
  const [bands, setBands] = React.useState<Bands | null>(null);
  React.useEffect(() => {
    getVisaExpireList()
      .then((rows) => {
        const b: Bands = { expired: 0, d30: 0, d60: 0, d90: 0 };
        for (const r of rows) {
          if (r.dday < 0) b.expired += 1;
          else if (r.dday <= 30) b.d30 += 1;
          else if (r.dday <= 60) b.d60 += 1;
          else b.d90 += 1;
        }
        setBands(b);
      })
      .catch(() => {});
  }, []);
  const n = (v: number | undefined) => (v === undefined ? "–" : v);

  return (
    <>
      <PageHeader
        title="체류기간 만료 임박 명단"
        subtitle="재적 학생의 체류기간: 이미 지난 경우와 30일 / 60일 / 90일 이내 구간 · 전체 인원은 표 아래에 표시"
        breadcrumb={["비자 관리", "만료 임박"]}
      />
      <CountBoxes
        items={[
          { num: n(bands?.expired), label: "기간 경과", tone: "red" },
          { num: n(bands?.d30), label: "30일 이내", tone: "red" },
          { num: n(bands?.d60), label: "31~60일", tone: "orange" },
          { num: n(bands?.d90), label: "61~90일", tone: "amber" },
        ]}
      />
      <VisaExpireTable />
    </>
  );
}
