"use client";

import * as React from "react";

import { SectionCard } from "@/components/common/section-card";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { reportKind, reportTime } from "@/components/ieqas/report-card";
import type { Track } from "@/lib/api/ieqas";
import { useQualitative } from "@/components/qualitative/state";
import { getReports, type ReportState } from "@/lib/api/reports";

/** The only thing 종합 판정 shows of the reports (WO-33, 7-1): one line and the way to 보고서 생성. */
export function ReportLink({ track, version }: { track: Track; /** loads again when it changes */ version: unknown }) {
  const [state, setState] = React.useState<ReportState | null>(null);
  React.useEffect(() => {
    if (track === "new") return;
    getReports(track)
      .then(setState)
      .catch(() => setState(null)); // the way there does not depend on it
  }, [track, version]);

  const qual = useQualitative(track === "new");
  const latest = state?.files[0];
  return (
    <SectionCard className="mt-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="text-[13px] font-bold text-slate-800">보고서</span>
        <span className="min-w-[200px] flex-1 text-[12px] font-medium text-slate-500">
          보고서는 &quot;보고서 생성&quot;에서 만듭니다.
          {qual && ` 정성 ${qual.settled} / ${qual.total} 완료 ·`}
          {track === "new" && " 신규 인증 보고서는 준비 중입니다."}
          {state && (latest ? ` 최근 ${reportKind(latest).text} · ${reportTime(latest)}` : " 만든 보고서 없음")}
          {!!state?.blocks.length && <span className="font-semibold text-orange"> · 먼저 해결할 항목이 있습니다</span>}
        </span>
        <Link
          href={`/dashboard/report?track=${track}`}
          className="rounded-md bg-blue px-3.5 py-1.5 text-[12px] font-bold text-white hover:brightness-110"
        >
          보고서 생성으로 이동
        </Link>
      </div>
    </SectionCard>
  );
}
