import { PageHeader } from "@/components/common/page-header";
import { KpiCard, KpiGrid } from "@/components/common/kpi-card";
import { SectionCard } from "@/components/common/section-card";
import { LineChartMini } from "@/components/common/charts";
import { EvidenceButton } from "@/components/common/evidence-modal";
import { LANG_TREND } from "@/data/language";

const REQ = [
  { group: "신입생", four: "TOPIK 3급 이상", two: "TOPIK 2급 이상" },
  { group: "재학생", four: "TOPIK 4급 이상", two: "TOPIK 3급 이상" },
];

export default function Page() {
  return (
    <>
      <PageHeader
        title="공인언어능력 대시보드"
        subtitle="학교유형별 TOPIK 급수 차등 · 신입/재학 구분"
        breadcrumb={["공인언어능력", "대시보드"]}
        right={
          <>
            <EvidenceButton indicator="공인언어능력" />
            <span className="rounded-full border border-[#F5D78A] bg-amber-lt px-[9px] py-[2px] text-[10px] font-bold text-amber-ink">
              신입 미달
            </span>
          </>
        }
      />

      <KpiGrid cols={2}>
        <KpiCard
          label="신입생 충족률"
          value="38%"
          valueTone="warn"
          sub="기준 40% · 152명/401명"
          tag={{ label: "기준 미달", tone: "caution" }}
        />
        <KpiCard
          label="재학생 충족률"
          value="42%"
          valueTone="good"
          sub="기준 40%"
          tag={{ label: "기준 충족", tone: "pass" }}
        />
      </KpiGrid>

      <SectionCard title="학교유형별 요구 등급">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-xs">
            <thead>
              <tr>
                {["구분", "4년제 / 대학원 / 대학원대학", "전문대 / 예체능"].map((h) => (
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
              {REQ.map((r) => (
                <tr
                  key={r.group}
                  className="[&>td]:border-b [&>td]:border-slate-100 [&>td]:py-[10px] [&>td]:pr-[10px] [&>td]:font-medium [&>td]:text-slate-600 last:[&>td]:border-b-0"
                >
                  <td>{r.group}</td>
                  <td>{r.four}</td>
                  <td>{r.two}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>

      <SectionCard title="연도별 충족률 추이">
        <LineChartMini data={LANG_TREND} color="var(--amber)" unit="%" />
      </SectionCard>
    </>
  );
}
