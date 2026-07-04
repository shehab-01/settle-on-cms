import { PageHeader } from "./page-header";

type PagePlaceholderProps = {
  title: string;
  subtitle?: string;
  breadcrumb?: string[];
  part?: string;
};

/** Temporary body for routes scaffolded in Part 1 but built in a later part. */
export function PagePlaceholder({
  title,
  subtitle,
  breadcrumb,
  part,
}: PagePlaceholderProps) {
  return (
    <>
      <PageHeader title={title} subtitle={subtitle} breadcrumb={breadcrumb} />
      <div className="rounded-xl border border-dashed border-slate-300 bg-white/60 px-6 py-12 text-center">
        <p className="text-[13px] font-bold text-slate-700">이 화면은 곧 구현됩니다</p>
        <p className="mt-1.5 text-[11.5px] font-medium text-slate-400">
          {part ? `${part}에서 변환 예정입니다.` : "다음 단계에서 변환 예정입니다."}
        </p>
      </div>
    </>
  );
}
