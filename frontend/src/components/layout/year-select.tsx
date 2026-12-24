"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { TRACK_LABEL } from "@/components/ieqas/format";
import type { Track } from "@/lib/api/ieqas";
import { startYear, type YearInfo } from "@/lib/api/tenant";
import { openYear } from "@/lib/eval-year";
import { cn } from "@/lib/utils";
import { useClosedYear, usePastYear, useYearStore } from "@/stores/year-store";

const STATE_LABEL: Record<YearInfo["state"], string> = {
  current: "진행 중",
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

function StartYear({ year, onClose }: { year: number; onClose: () => void }) {
  const [track, setTrack] = React.useState<Track | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function start() {
    if (!track) return;
    setBusy(true);
    setError(null);
    try {
      await startYear(year, track);
      openYear(year);
    } catch (e) {
      setError(e instanceof Error ? e.message : "시작하지 못했습니다.");
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !busy && onClose()}>
      <DialogContent className="sm:max-w-[460px]">
        <DialogHeader>
          <DialogTitle>{year} 평가연도 자료 입력을 시작할까요?</DialogTitle>
        </DialogHeader>
        <div className="space-y-3 text-[12px] leading-[1.7] text-slate-700">
          <p>
            빈 {year}년 자료를 만들고 그 연도로 이동합니다. 업로드·소명·설정은 {year}년에만 저장되고, 지금 연도의 자료와
            결과는 바뀌지 않습니다.
          </p>
          <fieldset>
            <legend className="mb-1.5 font-bold">{year}년에 신청한 트랙</legend>
            {(Object.keys(TRACK_LABEL) as Track[]).map((t) => (
              <label key={t} className="flex cursor-pointer items-center gap-2 py-1 font-semibold">
                <input type="radio" name="start-year-track" checked={track === t} onChange={() => setTrack(t)} disabled={busy} />
                {TRACK_LABEL[t]}
              </label>
            ))}
          </fieldset>
          <p className="text-[11px] text-slate-500">
            기준일 옵션은 지금 설정을 따르고 규모 입력값은 비어 있습니다. {year}년 대학 기준 설정에서 확인하세요.
          </p>
          {error && <p className="font-semibold text-red">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" size="sm" onClick={onClose} disabled={busy}>
            닫기
          </Button>
          <Button size="sm" onClick={start} disabled={!track || busy}>
            {busy ? "만드는 중…" : `${year}년 입력 시작`}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Under the app header while another year or a closed one is on the screen, so its data is never taken for the current
 * year's and nobody wonders why nothing can be changed. */
export function YearBanner() {
  const past = usePastYear();
  const current = useYearStore((s) => s.current);
  const closed = useClosedYear();
  if (past === null && closed === null) return null;
  return (
    <div
      role="status"
      className={cn(
        "flex flex-wrap items-center justify-center gap-x-3 gap-y-1 border-b px-4 py-2 text-[12px] font-semibold",
        closed === null ? "border-amber-200 bg-amber-lt text-amber-ink" : "border-slate-300 bg-slate-200 text-slate-700",
      )}
    >
      {closed === null ? (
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
