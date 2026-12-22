"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { getNationAnalysis, type NationAnalysisRow } from "@/data/nation";

export default function Page() {
  const [rows, setRows] = React.useState<NationAnalysisRow[]>([]);

  React.useEffect(() => {
    getNationAnalysis()
      .then(setRows)
      .catch(() => setRows([]));
  }, []);

  return (
    <>
      <PageHeader
        title="국적별 심층 분석"
        subtitle="국적 × 불법체류율 / 중도탈락률 / 언어능력 교차분석 · 인원은 재적 학생 (재학·휴학), 불법체류율은 그 인원 대비 · 중도탈락률과 언어능력은 인증지표와 같은 기준 (언어는 소명 후)"
        breadcrumb={["국적별 현황", "심층 분석"]}
      />
      <SimpleTable
        title="국적별 위험지표 교차표"
        columns={["국적", "재적 인원", "불법체류율", "중도탈락률", "언어능력충족"]}
        rows={rows.map((r) => [r.nation, r.count, r.illegal, r.dropout, r.lang])}
      />
    </>
  );
}
