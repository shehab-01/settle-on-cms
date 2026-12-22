import { axiosInstance } from "@/lib/api/client";
import type { DropoutRow, DropoutRiskRow } from "@/data/dropout";

/**
 * Dropout service — live. These endpoints exist on the backend (see
 * backend/api/routers/dropout.py), so there is NO USE_MOCK branch.
 *
 *   list → GET /dropout/list  (every dropout record)
 *   risk → GET /dropout/risk  (enrolled students on the low-attendance watchlist)
 */

export async function getDropoutList(): Promise<DropoutRow[]> {
  return axiosInstance.get<DropoutRow[]>("/dropout/list").then((r) => r.data);
}

export async function getDropoutRiskList(): Promise<DropoutRiskRow[]> {
  return axiosInstance.get<DropoutRiskRow[]>("/dropout/risk").then((r) => r.data);
}

/** 재학 students per attendance band; 정상 = 재학 students in no band. */
export type DropoutRiskSummary = { high: number; mid: number; watch: number; normal: number };

export async function getDropoutRiskSummary(): Promise<DropoutRiskSummary> {
  return axiosInstance.get<DropoutRiskSummary>("/dropout/risk/summary").then((r) => r.data);
}
