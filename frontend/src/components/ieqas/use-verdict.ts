"use client";

import * as React from "react";

import { getVerdict, type Verdict } from "@/lib/api/ieqas";

// One request shared by the components that mount together (home hero, KPI cards, headers, status row),
// reused for a few seconds so a later visit sees fresh results.
const REUSE_MS = 5_000;
let shared: { at: number; promise: Promise<Verdict> } | null = null;

/** The school's own track verdict (v2.3), or null while loading / on error. */
export function useOwnVerdict(): { verdict: Verdict | null; error: string | null } {
  const [verdict, setVerdict] = React.useState<Verdict | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    let alive = true;
    if (!shared || Date.now() - shared.at > REUSE_MS) {
      const promise = getVerdict().catch((e) => {
        shared = null; // let the next mount retry
        throw e;
      });
      shared = { at: Date.now(), promise };
    }
    shared.promise
      .then((v) => alive && setVerdict(v))
      .catch((e) => alive && setError(e instanceof Error ? e.message : "판정을 불러오지 못했습니다."));
    return () => {
      alive = false;
    };
  }, []);

  return { verdict, error };
}
