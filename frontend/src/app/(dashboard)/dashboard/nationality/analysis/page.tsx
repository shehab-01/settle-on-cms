import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { NATION_ANALYSIS } from "@/data/nation";

export default function Page() {
  return (
    <>
      <PageHeader
        title="국적별 심층 분석"
        subtitle="국적 × 불법체류율 / 중도탈락률 / 언어능력 교차분석"
        breadcrumb={["국적별 현황", "심층 분석"]}
      />
      <SimpleTable
        title="국적별 위험지표 교차표"
        columns={["국적", "인원", "불법체류율", "중도탈락률", "언어능력충족"]}
        rows={NATION_ANALYSIS.map((r) => [r.nation, r.count, r.illegal, r.dropout, r.lang])}
      />
    </>
  );
}
