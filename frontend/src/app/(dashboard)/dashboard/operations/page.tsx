import Link from "next/link";

import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import { OPS_KPIS, OPS_EVIDENCE } from "@/data/ops";
import { cn } from "@/lib/utils";

export default function Page() {
  return (
    <>
      <PageHeader
        title="운영센터"
        subtitle="국제처 실무 운영 현황 한눈에 보기"
        breadcrumb={["운영센터", "증빙자료"]}
      />

      <div className="mb-[18px] grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {OPS_KPIS.map((k) => (
          <Link
            key={k.label}
            href={k.href}
            className="rounded-xl border border-slate-100 bg-white px-[18px] py-4 shadow-[0_1px_2px_rgba(16,24,40,.05)] transition hover:-translate-y-px hover:shadow-[0_2px_6px_rgba(16,24,40,.06)]"
          >
            <div className="mb-[7px] text-[11.5px] font-bold text-slate-400">{k.label}</div>
            <div className={cn("text-[25px] font-extrabold tracking-[-.4px]", k.tone)}>
              {k.value}
              <span className="text-[13px] font-semibold text-slate-400"> 건</span>
            </div>
            <div className="mt-1.5 text-[10.5px] font-semibold text-slate-400">{k.sub}</div>
          </Link>
        ))}
      </div>

      <SectionCard
        title="증빙자료 통합 관리"
        action={
          <span className="text-[11px] font-semibold text-slate-400">
            지표별 증빙자료를 한 곳에서 조회 · 버전관리 · 제출현황 확인
          </span>
        }
      >
        <SimpleTable
          card={false}
          columns={["자료명", "지표", "버전", "제출여부", "담당자"]}
          rows={OPS_EVIDENCE.map((r) => [
            r.name, r.indicator, r.ver,
            <Pill key={r.name} tone={r.status.tone}>{r.status.label}</Pill>,
            r.owner,
          ])}
        />
      </SectionCard>
    </>
  );
}
