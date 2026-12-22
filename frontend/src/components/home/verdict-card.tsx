"use client";

import * as React from "react";

import { TenantLink as Link } from "@/components/common/tenant-link";
import { DETAIL_HREF, fmtRatio, judgmentLook, marginText, TRACK_LABEL, verdictSummary } from "@/components/ieqas/format";
import { getVerdict, type IndicatorKey, type Verdict } from "@/lib/api/ieqas";
import { useHomeSummary } from "@/lib/api/home";

/**
 * 인증관리 대시보드 card: the school's track verdict (v2.3) with each indicator's 소명 후 value and judgment,
 * then the 다음 조치 links from /home/summary. Replaces the /100 인증 준비도 card (WO v2.3 removed the score).
 */
export function VerdictCard() {
  const [verdict, setVerdict] = React.useState<Verdict | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const live = useHomeSummary();

  React.useEffect(() => {
    getVerdict()
      .then(setVerdict)
      .catch((e) => setError(e instanceof Error ? e.message : "판정을 불러오지 못했습니다."));
  }, []);

  const items = verdict ? verdict.detail.items.filter((i) => i.key !== "language") : [];
  const actions = live?.next_actions ?? [];

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl bg-gradient-to-br from-[#3B5BDB] to-[#5B7CFA] px-[26px] py-[22px] text-white shadow-[0_8px_20px_rgba(59,91,219,.22)]">
        <div className="min-w-0">
          <div className="text-[11px] font-bold opacity-75">
            {verdict ? `${TRACK_LABEL[verdict.track]} 트랙 · ${verdict.eval_year}` : "트랙별 종합 판정"}
          </div>
          <div className="mt-1 text-[20px] font-extrabold leading-tight">
            {verdict ? verdict.detail.label : (error ?? "불러오는 중…")}
          </div>
          {verdict && <div className="mt-1 text-xs font-semibold opacity-85">{verdictSummary(verdict)}</div>}
        </div>
        <div className="flex flex-wrap gap-[18px]">
          {items.map((item) => {
            const look = item.state === "missing" ? judgmentLook(null, "missing_input") : judgmentLook(item.judgment);
            const warn = look.tone === "red" || look.tone === "orange";
            const value = item.after ?? item.before;
            const margin = item.state === "missing" ? null : marginText({ margin: item.margin, unit: item.unit });
            const href = DETAIL_HREF[item.key as IndicatorKey] ?? "/dashboard/indicators";
            return (
              <Link key={item.key} href={href} className="text-center hover:opacity-90" title={margin ?? undefined}>
                <div className="text-sm font-extrabold tabular-nums">{value !== null ? `${fmtRatio(value)}%` : "—"}</div>
                <div className="mt-[3px] text-[10px] font-semibold opacity-80">{item.label}</div>
                <div className="mt-1 text-[10.5px] font-bold" style={warn ? { color: "#FBBF24" } : undefined}>
                  {item.state === "excluded" ? "제외" : look.text}
                </div>
              </Link>
            );
          })}
        </div>
      </div>

      {actions.length > 0 && (
        <div className="-mt-[10px] mb-4 rounded-b-xl bg-blue-lt px-[14px] pb-3 pt-[22px]">
          <div className="mb-[7px] text-[10.5px] font-bold uppercase tracking-[.04em] text-blue">다음 조치</div>
          {actions.map((a) => (
            <div key={a.label} className="flex items-center gap-2 py-[3px] text-[11.5px] font-semibold text-slate-700">
              <span className="text-blue">▸</span>
              {a.label}
              <Link
                href={a.href}
                className="ml-auto rounded-[7px] bg-blue-lt px-[9px] py-[3px] text-[10.5px] font-bold text-blue ring-1 ring-blue-md transition hover:bg-blue-md"
              >
                {a.cta}
              </Link>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
