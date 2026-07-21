"use client";

import * as React from "react";
import { Check } from "lucide-react";

import { getTenantConfig } from "@/lib/api/tenant";
import { useHomeSummary } from "@/lib/api/home";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { cn } from "@/lib/utils";

type State = "done" | "current" | "pending";
const DOT: Record<State, string> = {
  done: "bg-green text-white",
  current: "bg-blue text-white",
  pending: "bg-slate-200 text-slate-400",
};
const TXT: Record<State, string> = {
  done: "text-green",
  current: "text-blue",
  pending: "text-slate-400",
};

/**
 * 인증 Workflow — 학생관리 → 비자관리 → 인증지표 → 보고서 → 교육부 제출. Real counts:
 * enrollment from /tenant/config, 충족 지표 수 from /home/summary bars. Report /
 * submission steps stay 예정 (Phase 1-C).
 */
export function CertWorkflow() {
  const live = useHomeSummary();
  const [enrollment, setEnrollment] = React.useState<number | null>(null);

  React.useEffect(() => {
    getTenantConfig()
      .then((c) => setEnrollment(c.enrollment_count))
      .catch(() => {});
  }, []);

  const passed = (live?.bars ?? []).filter((b) => b.passed === true).length;
  const total = live?.bars?.length ?? 5;

  const steps: { label: string; sub: string; href: string; state: State }[] = [
    { label: "학생관리", sub: enrollment != null ? `${enrollment}명 등록` : "—", href: "/dashboard/students", state: "done" },
    { label: "비자관리", sub: "체류 모니터링", href: "/dashboard/visa", state: "done" },
    { label: "인증지표", sub: live ? `${passed}/${total}개 충족` : "—", href: "/dashboard/indicators", state: "current" },
    { label: "보고서 생성", sub: "예정", href: "/dashboard/history/docs", state: "pending" },
    { label: "교육부 제출", sub: "예정", href: "/dashboard/history", state: "pending" },
  ];

  return (
    <div className="rounded-xl border border-slate-100 bg-white px-3 py-[18px] shadow-[0_1px_2px_rgba(16,24,40,.05)] sm:px-5">
      <div className="flex items-start">
        {steps.map((s, i) => (
          <React.Fragment key={s.label}>
            <Link
              href={s.href}
              className="flex flex-1 flex-col items-center rounded-lg px-1.5 py-3 text-center transition hover:bg-slate-50"
            >
              <span
                className={cn(
                  "mb-1.5 flex size-9 items-center justify-center rounded-full text-[13px] font-extrabold",
                  DOT[s.state],
                )}
              >
                {s.state === "done" ? <Check className="size-4" /> : i + 1}
              </span>
              <span className={cn("text-[11.5px] font-bold", TXT[s.state])}>{s.label}</span>
              <span className="mt-0.5 text-[10px] font-medium text-slate-400">{s.sub}</span>
            </Link>
            {i < steps.length - 1 && (
              <div className="mt-[26px] h-0.5 w-4 shrink-0 rounded bg-slate-200 sm:w-6" />
            )}
          </React.Fragment>
        ))}
      </div>
    </div>
  );
}
