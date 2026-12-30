"use client";

import { useSearchParams } from "next/navigation";

import { TRACK_LABEL } from "@/components/ieqas/format";
import type { Track } from "@/lib/api/ieqas";
import type { TenantConfig } from "@/lib/api/tenant";
import { cn } from "@/lib/utils";
import { useDraftYear, useOtherYear } from "@/stores/year-store";

const TRACKS: Track[] = ["new", "monitoring", "survey"];

/** The track on the screen, in the address (``?track=``) so that 종합 판정 and 보고서 생성 open each other on the same
 * one; without it the school's own. A page that uses it needs a Suspense around it. */
export function useTrack(config: TenantConfig | null) {
  const asked = useSearchParams().get("track") as Track | null;
  const draft = useDraftYear();
  const other = useOtherYear();
  const past = other !== null && draft === null; // only the track it applied for: the others were never calculated then
  const own = (config?.track ?? null) as Track | null;
  const shown = own && !past && asked && TRACKS.includes(asked) ? asked : own;
  return { own, shown, past };
}

export function TrackTabs({
  own,
  shown,
  past,
  children,
}: ReturnType<typeof useTrack> & { /** the line beside the tabs */ children?: React.ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-center gap-2">
      <div className="flex rounded-lg border border-slate-200 bg-white p-0.5">
        {TRACKS.filter((t) => !past || t === own).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => window.history.replaceState(null, "", `?track=${t}`)}
            className={cn(
              "rounded-md px-3.5 py-1.5 text-[12.5px] font-bold transition",
              shown === t ? "bg-blue text-white" : "text-slate-600 hover:text-blue",
            )}
          >
            {TRACK_LABEL[t]}
            {own === t && <span className="ml-1 text-[10px] font-semibold opacity-80">(신청)</span>}
          </button>
        ))}
      </div>
      <span className="text-[11.5px] font-medium text-slate-500">
        {past ? "지난 연도는 그해 신청한 트랙만 보여 줍니다." : children}
      </span>
    </div>
  );
}
