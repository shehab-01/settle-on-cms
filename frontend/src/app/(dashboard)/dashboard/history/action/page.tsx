import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { HIST_ACTIONS } from "@/data/history";

export default function Page() {
  return (
    <>
      <PageHeader title="조치내역 타임라인" breadcrumb={["인증이력", "조치내역"]} />
      <SectionCard>
        {HIST_ACTIONS.map((a) => (
          <div key={a.title} className="flex items-start gap-[11px] py-[9px]">
            <div className="mt-[5px] size-2 shrink-0 rounded-full" style={{ background: a.color }} />
            <div>
              <div className="text-xs font-bold text-slate-700">{a.title}</div>
              <div className="mt-0.5 text-[11px] font-medium text-slate-400">{a.meta}</div>
            </div>
          </div>
        ))}
      </SectionCard>
    </>
  );
}
