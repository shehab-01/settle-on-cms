import { PageHeader } from "@/components/common/page-header";

export default function Page() {
  return (
    <>
      <PageHeader title="공지사항 관리" breadcrumb={["운영센터", "공지사항"]} />
      <div className="rounded-xl border border-dashed border-slate-200 bg-white px-6 py-16 text-center">
        <div className="text-sm font-semibold text-slate-500">준비 중인 기능입니다</div>
        <p className="mt-1.5 text-xs text-slate-400">
          공지사항 관리는 이후 단계에서 제공될 예정입니다.
        </p>
      </div>
    </>
  );
}
