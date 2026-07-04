import { PageHeader } from "@/components/common/page-header";
import { KpiCard, KpiGrid } from "@/components/common/kpi-card";
import { SectionCard } from "@/components/common/section-card";
import { Notice } from "@/components/common/notice";
import { Pill } from "@/components/common/pill";
import { LineChartMini } from "@/components/common/charts";
import { EvidenceButton } from "@/components/common/evidence-modal";
import { RuleSimulator } from "@/components/illegal-stay/rule-simulator";
import { cn } from "@/lib/utils";

const TREND = [
  { label: "1월", value: 1.2 },
  { label: "2월", value: 1.4 },
  { label: "3월", value: 1.5 },
  { label: "4월", value: 1.6 },
  { label: "5월", value: 1.7 },
  { label: "6월", value: 1.8 },
];

const COMPARE = {
  labels: ["불법체류율", "중도탈락률", "등록금부담률", "법령이수율", "언어능력(신입)"],
  cols: [
    { head: "교육부 기준 (인증유지 · 4년제 · 847명)", values: ["2.0% 미만", "6.5% 미만", "70% 이상", "60% 이상", "40% 이상"] },
    { head: "대학 자체 기준 (내부 목표)", values: ["1.5% 미만", "5.5% 미만", "80% 이상", "75% 이상", "45% 이상"] },
  ],
  current: [
    { v: "1.8%", tone: "text-amber-ink" },
    { v: "5.2%", tone: "text-green" },
    { v: "88%", tone: "text-green" },
    { v: "72%", tone: "text-green" },
    { v: "38%", tone: "text-amber-ink" },
  ],
};

export default function Page() {
  return (
    <>
      <PageHeader
        title="불법체류율 모니터링 현황"
        subtitle="기본요건(필수충족) · 3단계 위험상태 자동분류"
        breadcrumb={["불법체류율", "모니터링 현황"]}
        right={
          <>
            <EvidenceButton indicator="불법체류율" />
            <span className="rounded-full border border-red-md bg-red-lt px-[11px] py-[3px] text-[11.5px] font-bold text-red">
              CERTIFICATION_RISK
            </span>
          </>
        }
      />

      <KpiGrid cols={3}>
        <KpiCard label="산출값" value="1.8%" valueTone="warn" sub="15명 / 847명" />
        <KpiCard
          label="적용 기준"
          value="2.0% 미만"
          valueClassName="text-[19px]"
          sub="인증유지 · 4년제 · 150~1,000명"
        />
        <KpiCard
          label="실태조사 위험기준"
          value="5.0% 이상"
          valueTone="bad"
          valueClassName="text-[19px]"
        />
      </KpiGrid>

      <RuleSimulator />

      <SectionCard
        title="대학별 기준은 어떻게 관리되는가"
        action={<Pill tone="blue">Rule Engine 투명성</Pill>}
        className="mb-4"
      >
        <p className="mb-1 text-xs leading-[1.7] text-slate-500">
          SettleOn은 교육부 공식 기준을 기본값으로 두되, 대학이 더 엄격한 자체 목표를 별도로 설정할 수
          있습니다. 실제 판정·인증 결과는 항상 교육부 기준으로 산출되며, 대학 자체 기준은 내부 조기경보
          강화용으로만 사용됩니다.
        </p>

        <div className="mt-3 grid grid-cols-1 overflow-hidden rounded-xl border border-slate-200 md:grid-cols-3">
          {COMPARE.cols.map((col) => (
            <div key={col.head} className="border-b border-slate-200 p-4 md:border-b-0 md:border-r">
              <div className="mb-[10px] text-[10.5px] font-bold uppercase tracking-[.04em] text-slate-400">
                {col.head}
              </div>
              {COMPARE.labels.map((label, i) => (
                <div
                  key={label}
                  className="flex justify-between border-b border-black/[.04] py-[6px] text-xs font-semibold text-slate-700 last:border-none"
                >
                  <span>{label}</span>
                  <span>{col.values[i]}</span>
                </div>
              ))}
            </div>
          ))}
          <div className="bg-blue-lt p-4">
            <div className="mb-[10px] text-[10.5px] font-bold uppercase tracking-[.04em] text-blue">
              현재 적용 / 산출값
            </div>
            {COMPARE.labels.map((label, i) => (
              <div
                key={label}
                className="flex justify-between border-b border-black/[.04] py-[6px] text-xs font-semibold text-slate-700 last:border-none"
              >
                <span>{label}</span>
                <span className={cn("font-bold", COMPARE.current[i].tone)}>{COMPARE.current[i].v}</span>
              </div>
            ))}
          </div>
        </div>

        <Notice tone="info">
          대학 자체 기준보다 완화되어 있어도 교육부 기준만 충족하면 인증에는 문제가 없습니다. 다만
          SettleOn은 더 엄격한 자체 기준을 함께 보여줌으로써, 인증 탈락 전에 미리 관리할 수 있도록 돕습니다.
        </Notice>
      </SectionCard>

      <SectionCard title="월별 추이">
        <LineChartMini data={TREND} color="var(--red)" unit="%" />
      </SectionCard>
    </>
  );
}
