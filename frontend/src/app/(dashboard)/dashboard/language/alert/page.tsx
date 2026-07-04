import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { AlertStats } from "@/components/common/alert-stats";
import { Pill } from "@/components/common/pill";
import { LangAlertForm } from "@/components/language/lang-alert-form";

export default function Page() {
  return (
    <>
      <PageHeader
        title="한국어 능력 — 알림 발송"
        subtitle="TOPIK 취득 촉구 알림"
        breadcrumb={["공인언어능력", "알림 발송"]}
      />

      <AlertStats
        items={[
          { num: 193, label: "미응시" },
          { num: 54, label: "2급" },
          { num: 80, label: "3급" },
          { num: 327, label: "발송 대상", accent: true },
        ]}
      />

      <LangAlertForm />

      <SectionCard title="발송 이력">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-xs">
            <thead>
              <tr>
                {["발송일시", "대상", "인원", "언어", "상태"].map((h) => (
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
              <tr className="[&>td]:py-[10px] [&>td]:pr-[10px] [&>td]:font-medium [&>td]:text-slate-600">
                <td>2026.06.10 09:00</td>
                <td>미응시</td>
                <td>193명</td>
                <td>한국어</td>
                <td>
                  <Pill tone="green">완료</Pill>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </SectionCard>
    </>
  );
}
