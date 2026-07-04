import { PageHeader } from "@/components/common/page-header";
import { KpiCard, KpiGrid } from "@/components/common/kpi-card";
import { SectionCard } from "@/components/common/section-card";
import { Notice } from "@/components/common/notice";
import { Pill } from "@/components/common/pill";
import { EvidenceButton } from "@/components/common/evidence-modal";
import { cn } from "@/lib/utils";

const CRITERIA = [
  { type: "4년제 / 대학원대", region: "수도권", std: "80% 이상", current: false },
  { type: "4년제 / 대학원대", region: "비수도권", std: "70% 이상 ← 현재 적용", current: true },
  { type: "전문대", region: "전 지역", std: "70% 이상", current: false },
];

export default function Page() {
  return (
    <>
      <PageHeader
        title="등록금부담률 대시보드"
        subtitle="학교유형 × 지역(수도권/비수도권) 차등기준"
        breadcrumb={["등록금부담률", "대시보드"]}
        right={
          <>
            <EvidenceButton indicator="등록금부담률" />
            <Pill tone="green">충족</Pill>
          </>
        }
      />

      <KpiGrid cols={3}>
        <KpiCard label="산출값" value="88%" valueTone="good" sub="외국인/내국인 1인당 실부담 등록금 비교" />
        <KpiCard label="적용 기준" value="70% 이상" valueClassName="text-[19px]" sub="4년제 · 비수도권" />
        <KpiCard label="대학 소재지" value="비수도권" valueClassName="text-[17px] text-blue" />
      </KpiGrid>

      <SectionCard title="학교유형 × 지역 기준표">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-xs">
            <thead>
              <tr>
                {["학교유형", "지역", "기준"].map((h) => (
                  <th
                    key={h}
                    className="whitespace-nowrap border-b border-slate-200 pb-[9px] pr-[10px] text-left text-[10.5px] font-bold uppercase tracking-[.04em] text-slate-400"
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {CRITERIA.map((row, i) => (
                <tr
                  key={i}
                  className={cn(
                    "[&>td]:border-b [&>td]:border-slate-100 [&>td]:py-[10px] [&>td]:pr-[10px] [&>td]:text-slate-600 last:[&>td]:border-b-0",
                    row.current && "bg-blue-lt [&>td]:font-bold [&>td]:text-blue",
                  )}
                >
                  <td>{row.type}</td>
                  <td>{row.region}</td>
                  <td>{row.std}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Notice tone="info">
          실부담 등록금 = 등록금 납입총액 − 장학금 수혜총액. 장학금을 과다 수혜한 학생이 많을수록 분자가
          줄어 이 비율이 낮아집니다. 등록금 미납자는 산정대상에서 제외되어 이 지표에 직접 영향을 주지
          않으므로 명단에서 제외했습니다.
        </Notice>
      </SectionCard>
    </>
  );
}
