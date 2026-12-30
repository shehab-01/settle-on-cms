"use client";

import * as React from "react";

import { Pill, type PillTone } from "@/components/common/pill";
import type { Track } from "@/lib/api/ieqas";
import { getQualitative, type QualOverview, type QualState } from "@/lib/api/qualitative";

export const QUAL_LOOK: Record<QualState, { text: string; tone: PillTone }> = {
  none: { text: "미작성", tone: "slate" },
  writing: { text: "작성 중", tone: "amber" },
  done: { text: "완료", tone: "green" },
  na: { text: "해당없음", tone: "green" },
};

export function QualPill({ of, className }: { of: { state: QualState; needs_reason?: boolean }; className?: string }) {
  return (
    <Pill tone={QUAL_LOOK[of.state].tone} className={className}>
      {of.needs_reason ? "사유 필요" : QUAL_LOOK[of.state].text}
    </Pill>
  );
}

export type QualFrom = "verdict" | "report";

/** 정성 실적 자료, opened on one 지표; `from` and `track` give it the way back. */
export function qualHref(from: QualFrom, code?: string, track: Track = "new"): string {
  return `/dashboard/qualitative?${code ? `code=${code}&` : ""}from=${from}${track === "new" ? "" : `&track=${track}`}`;
}

/** How far the six are; null until loaded, or when it could not be. */
export function useQualitative(wanted = true): QualOverview | null {
  const [state, setState] = React.useState<QualOverview | null>(null);
  React.useEffect(() => {
    if (!wanted) return;
    getQualitative()
      .then(setState)
      .catch(() => setState(null));
  }, [wanted]);
  return wanted ? state : null;
}
