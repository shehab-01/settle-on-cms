"use client";

import { PageHeader } from "@/components/common/page-header";
import { KpiCard } from "@/components/common/kpi-card";
import { SectionCard } from "@/components/common/section-card";
import { Notice } from "@/components/common/notice";
import { Pill } from "@/components/common/pill";
import { EvidenceButton } from "@/components/common/evidence-modal";
import { TrendChartOrEmpty } from "@/components/common/trend-chart";
import { RuleSimulator } from "@/components/illegal-stay/rule-simulator";
import {
  useCertificationSummary,
  useIndicatorTrends,
  IndicatorBadge,
  IndicatorKpis,
} from "@/components/common/indicator-dashboard";
import type { SummaryIndicator } from "@/lib/api/indicators";
import { cn } from "@/lib/utils";

const RISK_LABEL: Record<string, { label: string; tone: "good" | "warn" | "bad" }> = {
  NORMAL: { label: "정상 (NORMAL)", tone: "good" },
  CERTIFICATION_RISK: { label: "인증위험", tone: "warn" },
  INVESTIGATION_RISK: { label: "실태조사 위험", tone: "bad" },
};

/** 5-indicator live comparison — every 기준/산출값 comes from /indicators/summary. */
function CompareRow({ label, ind }: { label: string; ind: SummaryIndicator }) {
  return (
    <tr className="[&>td]:border-b [&>td]:border-black/[.04] [&>td]:py-[6px] [&>td]:text-xs [&>td]:font-semibold last:[&>td]:border-none">
      <td className="text-slate-700">{label}</td>
      <td className="text-slate-500">{ind?.threshold_label ?? "–"}</td>
      <td className={cn("font-bold", ind ? (ind.passed ? "text-green" : "text-amber-ink") : "text-slate-400")}>
        {ind?.value_label ?? "데이터 없음"}
      </td>
      <td>
        {ind ? (
          <Pill tone={ind.passed ? "green" : "amber"}>{ind.passed ? "충족" : "미달"}</Pill>
        ) : (
          <Pill tone="slate">–</Pill>
        )}
      </td>
    </tr>
  );
}

export default function Page() {
  const { summary } = useCertificationSummary();
  const trends = useIndicatorTrends();
  const ind = summary?.mandatory.illegal_stay ?? null;
  const risk = RISK_LABEL[ind?.risk_status ?? "NORMAL"] ?? RISK_LABEL.NORMAL;

  return (
    <>
      <PageHeader
        title="불법체류율 모니터링 현황"
        subtitle="기본요건(필수충족) · 3단계 위험상태 자동분류"
        breadcrumb={["불법체류율", "모니터링 현황"]}
        right={
          <>
            <EvidenceButton indicator="불법체류율" />
            <IndicatorBadge ind={ind} />
          </>
        }
      />

      <IndicatorKpis
        ind={ind}
        third={
          <KpiCard
            label="위험상태"
            value={ind ? risk.label : "–"}
            valueTone={ind ? risk.tone : "default"}
            valueClassName="text-[19px]"
            sub="실태조사 비율기준 구간 기반 자동분류"
          />
        }
      />

      <RuleSimulator />

      <SectionCard
        title="교육부 기준 vs 현재 산출값"
        action={<Pill tone="blue">Rule Engine 투명성</Pill>}
        className="mb-4"
      >
        <p className="mb-1 text-xs leading-[1.7] text-slate-500">
          모든 기준과 산출값은 DB 룰북과 업로드된 데이터에서 실시간으로 계산됩니다. 판정·인증 결과는
          항상 교육부 기준으로 산출되며, 기준이 바뀌면 데이터 수정만으로 반영됩니다.
        </p>

        <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200 p-4">
          <table className="w-full border-collapse">
            <thead>
              <tr>
                {["지표", "교육부 기준 (현재 적용)", "현재 산출값", "판정"].map((h) => (
                  <th
                    key={h}
                    className="border-b border-slate-200 pb-[9px] pr-[10px] text-left text-[10.5px] font-bold uppercase tracking-[.04em] text-slate-400"
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <CompareRow label="불법체류율" ind={summary?.mandatory.illegal_stay ?? null} />
              <CompareRow label="중도탈락률" ind={summary?.core.dropout ?? null} />
              <CompareRow label="등록금부담률" ind={summary?.core.tuition ?? null} />
              <CompareRow label="법령이수율" ind={summary?.core.law_education ?? null} />
              <CompareRow label="언어능력(신입)" ind={summary?.core.language.new ?? null} />
              <CompareRow label="언어능력(재학)" ind={summary?.core.language.enrolled ?? null} />
            </tbody>
          </table>
        </div>

        <Notice tone="info">
          위험상태(NORMAL/인증위험/실태조사 위험)는 인증 통과 여부와 별개의 조기경보 분류입니다.
          실태조사 비율기준(재적 30명 이상 구간)에 도달하면 실태조사 위험으로 표시됩니다.
        </Notice>
      </SectionCard>

      <SectionCard title="연도별 추이">
        <TrendChartOrEmpty points={trends?.["ILLEGAL_STAY"]} color="var(--red)" />
      </SectionCard>
    </>
  );
}
