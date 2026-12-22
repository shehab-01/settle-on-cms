"use client";

import * as React from "react";

import { TenantLink as Link } from "@/components/common/tenant-link";
import { DETAIL_HREF, fmtRatio, judgmentLook, marginText, TRACK_LABEL, verdictSummary } from "@/components/ieqas/format";
import { getVerdict, type IndicatorKey, type Verdict, type VerdictItem } from "@/lib/api/ieqas";

// 교육부 모니터링 제출 마감 — CEO 디자인 기준값(7/31). Client-side countdown only.
function ddayToSubmission(evalYear?: number | null): { days: number; label: string } {
  const now = new Date();
  const baseYear = evalYear ?? now.getFullYear();
  let target = new Date(baseYear, 6, 31);
  if (target.getTime() < now.getTime()) target = new Date(baseYear + 1, 6, 31);
  const days = Math.max(0, Math.ceil((target.getTime() - now.getTime()) / 86_400_000));
  return { days, label: "7월 31일" };
}

const HERO_TONE: Record<Verdict["verdict"], string> = {
  pass: "bg-white/15 ring-white/25",
  not_designated: "bg-white/15 ring-white/25",
  on_hold: "bg-white/15 ring-white/25",
  fail: "bg-[#FBBF24]/25 ring-[#FBBF24]/60",
  designated: "bg-[#FBBF24]/25 ring-[#FBBF24]/60",
  fail_candidate: "bg-[#FBBF24]/25 ring-[#FBBF24]/60",
  incomplete: "bg-white/10 ring-white/25",
};

function ItemCell({ item }: { item: VerdictItem }) {
  const look = item.state === "missing" ? judgmentLook(null, "missing_input") : judgmentLook(item.judgment);
  const warn = look.tone === "red" || look.tone === "orange";
  const value = item.after ?? item.before;
  const margin = marginText({ margin: item.margin, unit: item.unit });
  const href = DETAIL_HREF[item.key as IndicatorKey];
  const body = (
    <>
      <div className="mb-1.5 text-[11px] font-semibold opacity-75">{item.label}</div>
      <div className="text-[20px] font-extrabold leading-none tabular-nums">
        {value !== null ? `${fmtRatio(value)}%` : "—"}
      </div>
      <div className="mt-1.5 text-[11.5px] font-bold" style={warn ? { color: "#FBBF24" } : undefined}>
        {item.state === "excluded" ? "제외" : look.text}
        {margin && item.state !== "missing" ? <span className="ml-1 font-semibold opacity-80">· {margin}</span> : null}
      </div>
    </>
  );
  return href ? (
    <Link href={href} className="block rounded-lg px-2 py-1.5 transition hover:bg-white/10">
      {body}
    </Link>
  ) : (
    <div className="px-2 py-1.5">{body}</div>
  );
}

/**
 * Home hero: the school's track verdict from the v2.3 calculation (WO §4) with each 핵심 indicator's
 * 소명 후 value, judgment and 여유폭. Replaces the /100 인증 준비도 score, which the WO removed.
 */
export function VerdictHero() {
  const [verdict, setVerdict] = React.useState<Verdict | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    getVerdict()
      .then(setVerdict)
      .catch((e) => setError(e instanceof Error ? e.message : "판정을 불러오지 못했습니다."));
  }, []);

  const dday = ddayToSubmission(verdict?.eval_year);
  const items = verdict ? verdict.detail.items.filter((i) => i.key !== "language") : [];

  return (
    <div className="rounded-2xl bg-gradient-to-br from-[#2B4BC0] to-[#2563EB] px-6 py-6 text-white shadow-[0_10px_30px_rgba(37,99,235,.28)] sm:px-8 sm:py-7">
      <div className="flex flex-wrap items-start justify-between gap-6">
        <div className="min-w-0 flex-1">
          <div className="mb-2 text-[12px] font-bold uppercase tracking-[.08em] opacity-70">
            교육국제화 인증 · {verdict ? `${TRACK_LABEL[verdict.track]} 트랙 · ${verdict.eval_year}` : "트랙별 종합 판정"}
          </div>
          <div className="text-[26px] font-black leading-tight tracking-tight sm:text-[30px]">
            {verdict ? verdict.detail.label : error ? "판정을 불러오지 못했습니다" : "불러오는 중…"}
          </div>
          {verdict && (
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <span className={`rounded-full px-3.5 py-1 text-[12px] font-bold ring-1 ${HERO_TONE[verdict.verdict]}`}>
                {verdictSummary(verdict)}
              </span>
              <Link href="/dashboard/indicators" className="text-[12px] font-semibold opacity-85 hover:underline">
                트랙별 종합 판정 →
              </Link>
            </div>
          )}
          {error && <div className="mt-2 text-[12px] font-semibold opacity-80">{error}</div>}
        </div>

        <div className="text-right">
          <div className="mb-1 text-[12px] font-semibold uppercase tracking-[.04em] opacity-70">교육부 제출까지</div>
          <div className="text-[40px] font-black leading-none tracking-[-1px]">{dday.days}</div>
          <div className="mt-1.5 text-[12px] font-semibold opacity-75">일 남음 · {dday.label}</div>
        </div>
      </div>

      {items.length > 0 && (
        <div className="mt-6 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3 lg:grid-cols-6">
          {items.map((item) => (
            <ItemCell key={item.key} item={item} />
          ))}
        </div>
      )}
    </div>
  );
}
