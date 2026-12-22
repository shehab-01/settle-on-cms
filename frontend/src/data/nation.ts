import { axiosInstance } from "@/lib/api/client";
import type { PillTone } from "@/components/common/pill";

export type NationStatus = "재학" | "휴학" | "졸업" | "제적" | "자퇴" | "수료";

export type NationListRow = {
  id: string;
  name: string;
  nation: string;
  dept: string;
  status: NationStatus;
};

export async function getNationList(): Promise<NationListRow[]> {
  return axiosInstance.get<NationListRow[]>("/nation/list").then((r) => r.data);
}

export type NationSummary = {
  total: number;
  distinct_countries: number;
  by_nation: { nation: string; count: number; pct: number }[];
};

/** Live: 재적 students (재학·휴학) by nationality, for the 분포 대시보드 + home chart. */
export async function getNationSummary(): Promise<NationSummary> {
  return axiosInstance.get<NationSummary>("/nation/summary").then((r) => r.data);
}

export type NationAnalysisRow = {
  nation: string;
  count: string;
  illegal: string;
  dropout: string;
  lang: string;
};

/** LIVE — 국적 × 불법체류/중도탈락/언어 교차표, derived from uploaded data. */
export async function getNationAnalysis(): Promise<NationAnalysisRow[]> {
  return axiosInstance
    .get<NationAnalysisRow[]>("/nation/analysis")
    .then((r) => r.data);
}

export const NATION_STATUS_TONE: Record<NationStatus, PillTone> = {
  재학: "green",
  휴학: "amber",
  졸업: "slate",
  제적: "red",
  자퇴: "red",
  수료: "slate",
};

/** 학적상태 counted as 재적 (the 국적 counts, the 비자 summary and the 알림 targets). */
export const CURRENT_STATUSES: NationStatus[] = ["재학", "휴학"];
