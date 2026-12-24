"use client";

import * as React from "react";

import { StartYear } from "@/components/settings/start-year";
import type { YearInfo } from "@/lib/api/tenant";
import { openYear } from "@/lib/eval-year";
import { cn } from "@/lib/utils";
import { useClosedYear, useDraftYear, useOtherYear, useYearStore } from "@/stores/year-store";

const STATE_LABEL: Record<YearInfo["state"], string> = {
  current: "진행 중",
  draft: "초안 · 확인용",
  input: "지난 연도 입력 중",
  not_started: "입력 시작…",
};

/** 평가연도 selector at the right of every page's head (WO-Y1). A past year not used yet asks for its track first. */
export function YearSelect() {
  const { years, year, current } = useYearStore();
  const [starting, setStarting] = React.useState<number | null>(null);
  if (current === null || year === null) return null;

  function pick(value: string) {
    const next = years.find((y) => y.year === Number(value));
    if (!next || next.year === year) return;
    if (next.state === "not_started") setStarting(next.year);
    else openYear(next.year === current ? null : next.year);
  }

  return (
    <>
      <select
        aria-label="평가연도"
        value={year}
        onChange={(e) => pick(e.target.value)}
        className={cn(
          "h-9 rounded-lg border bg-white px-2.5 text-[12px] font-bold outline-none focus:border-blue",
          year === current ? "border-slate-200 text-slate-700" : "border-amber-300 text-amber-ink",
        )}
      >
        {years.map((y) => (
          <option key={y.year} value={y.year}>
            평가연도 {y.year} · {y.closed ? "마감" : STATE_LABEL[y.state]}
          </option>
        ))}
      </select>
      {starting !== null && <StartYear year={starting} onClose={() => setStarting(null)} />}
    </>
  );
}

/** Under the app header while another year, the 초안 (WO-Y8) or a closed one is on the screen, so its data is never taken for the current
 * year's and nobody wonders why nothing can be changed. */
export function YearBanner() {
  const past = useOtherYear();
  const current = useYearStore((s) => s.current);
  const closed = useClosedYear();
  const draft = useDraftYear();
  if (past === null && closed === null) return null;
  return (
    <div
      role="status"
      className={cn(
        "flex flex-wrap items-center justify-center gap-x-3 gap-y-1 border-b px-4 py-2 text-[12px] font-semibold",
        closed === null ? "border-amber-200 bg-amber-lt text-amber-ink" : "border-slate-300 bg-slate-200 text-slate-700",
      )}
    >
      {draft !== null ? (
        <span>
          <b>{draft} · 초안 · 확인용 — 제출용 값이 아닙니다.</b> 업로드, 소명, 설정은 {draft}년에만 저장되고, 내려받는 양식 파일에는 &ldquo;초안&rdquo;이
          표시됩니다.
        </span>
      ) : closed === null ? (
        <span>
          <b>평가연도 {past} · 지난 연도 입력 중</b> — 업로드, 소명, 설정은 {past}년 자료에만 저장됩니다.
        </span>
      ) : (
        <span>
          <b>평가연도 {closed} · 마감됨 · 읽기 전용</b> — 업로드, 소명, 설정을 바꿀 수 없습니다. 마감 해제는 대학 기준 설정에서 관리자가 합니다.
        </span>
      )}
      {past !== null && (
        <button
          type="button"
          onClick={() => openYear(null)}
          className="rounded-md border border-current bg-white px-2.5 py-0.5 text-[11.5px] font-bold hover:opacity-80"
        >
          {current}년으로 돌아가기
        </button>
      )}
    </div>
  );
}
