"use client";

import * as React from "react";

import { getIndicatorTrends, type IndicatorTrends } from "@/lib/api/indicators";

/** Fetch indicator trend series once (across eval years). */
export function useIndicatorTrends() {
  const [trends, setTrends] = React.useState<IndicatorTrends | null>(null);
  React.useEffect(() => {
    let alive = true;
    getIndicatorTrends()
      .then((t) => alive && setTrends(t))
      .catch(() => alive && setTrends({}));
    return () => {
      alive = false;
    };
  }, []);
  return trends;
}
