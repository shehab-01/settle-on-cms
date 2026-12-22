import * as React from "react";

import { axiosInstance } from "@/lib/api/client";

/** Live counts the 알림 발송 screens offer as targets (GET /targets, decision #126). */
export type AlertTargets = {
  dropout_risk: { high: number; mid: number; watch: number; normal: number };
  visa: { expired: number; d30: number; d60: number; d90: number }; // 재적 students; bands do not overlap
  illegal: number; // 불법체류 확인 (양식 5)
  lang: { total: number; new: number; enrolled: number; below: number; no_score: number }; // students, 소명 후
  law_unfinished: number;
  tuition: { "30": number; "50": number }; // students with a semester under 30% / 50% 실부담률
  nations: { nation: string; count: number }[]; // 재적 students
};

export async function getAlertTargets(): Promise<AlertTargets> {
  return axiosInstance.get<AlertTargets>("/targets").then((r) => r.data);
}

export function useAlertTargets(): AlertTargets | null {
  const [targets, setTargets] = React.useState<AlertTargets | null>(null);
  React.useEffect(() => {
    let alive = true;
    getAlertTargets()
      .then((t) => alive && setTargets(t))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);
  return targets;
}

/** "(n명)" once loaded, "(…)" before. */
export function headcount(n: number | undefined, unit = "명"): string {
  return n === undefined ? "(…)" : `(${n}${unit})`;
}
