import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { Notice } from "@/components/common/notice";
import { Pill } from "@/components/common/pill";

const FLOW = ["담당자 확인", "출입국 신고", "학적 처리(제적)"];

export default function Page() {
  return (
    <>
      <PageHeader
        title="불법체류 신고 처리"
        subtitle="담당자 확인 → 출입국 신고 → 학적 처리"
        breadcrumb={["불법체류율", "신고 처리"]}
      />

      <div className="my-3 flex flex-wrap items-center gap-[7px]">
        {FLOW.map((step) => (
          <span key={step} className="flex items-center gap-[7px]">
            <span className="rounded-lg bg-slate-100 px-[15px] py-[9px] text-[11.5px] font-bold text-slate-600">
              {step}
            </span>
            <span className="text-[13px] text-slate-300">→</span>
          </span>
        ))}
        <span className="rounded-lg bg-green-lt px-[15px] py-[9px] text-[11.5px] font-bold text-green">
          처리 완료
        </span>
      </div>

      <SectionCard>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-xs">
            <thead>
              <tr>
                {["학번", "이름", "확인일", "담당자", "처리상태"].map((h) => (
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
                <td>20221045</td>
                <td>Pham T.</td>
                <td>2026.06.20</td>
                <td>국제처 김담당</td>
                <td>
                  <Pill tone="amber">신고 진행중</Pill>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <Notice tone="warn">
          is_illegal_stay=true 처리된 건은 audit_logs에 자동 기록되며 수정·삭제가 불가능합니다.
        </Notice>
      </SectionCard>
    </>
  );
}
