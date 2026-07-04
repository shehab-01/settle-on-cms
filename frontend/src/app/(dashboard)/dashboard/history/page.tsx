import { PageHeader } from "@/components/common/page-header";
import { Pill } from "@/components/common/pill";
import { HIST_YEARS } from "@/data/history";
import { cn } from "@/lib/utils";

export default function Page() {
  return (
    <>
      <PageHeader
        title="연도별 인증·모니터링 결과"
        subtitle="2025년 인증 이후 연속 모니터링 이력"
        breadcrumb={["인증이력", "연도별 결과"]}
      />
      {HIST_YEARS.map((y) => (
        <div
          key={y.year}
          className={cn(
            "mb-2.5 flex items-center gap-4 rounded-xl border border-slate-100 bg-white px-[18px] py-4",
            y.dim && "opacity-55",
          )}
        >
          <div className="w-16 shrink-0 text-xl font-extrabold text-slate-800">{y.year}</div>
          <div className="flex-1">
            <div className="text-[12.5px] font-bold text-slate-800">{y.title}</div>
            <div className="mt-[3px] text-[11px] font-medium text-slate-400">{y.sub}</div>
          </div>
          <Pill tone={y.badge.tone}>{y.badge.label}</Pill>
        </div>
      ))}
    </>
  );
}
