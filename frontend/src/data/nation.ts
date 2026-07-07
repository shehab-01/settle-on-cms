import { seeded, pick, studentId, studentName, NATIONS, DEPTS } from "@/lib/seeded";
import { axiosInstance } from "@/lib/api/client";
import type { PillTone } from "@/components/common/pill";

export type NationStatus = "재학" | "휴학" | "졸업" | "제적";

export type NationListRow = {
  id: string;
  name: string;
  nation: string;
  dept: string;
  status: NationStatus;
};

/** 국적별 명단 (샘플 60명, seed 9009). */
export function generateNationList(): NationListRow[] {
  const rng = seeded(9009);
  const rows: NationListRow[] = [];
  for (let i = 0; i < 60; i++) {
    const id = studentId(rng, i);
    const name = studentName(rng);
    const nation = pick(rng, NATIONS);
    const dept = pick(rng, DEPTS);
    const status: NationStatus = rng() < 0.92 ? "재학" : "휴학";
    rows.push({ id, name, nation, dept, status });
  }
  return rows;
}

export async function getNationList(): Promise<NationListRow[]> {
  return axiosInstance.get<NationListRow[]>("/nation/list").then((r) => r.data);
}

export type NationSummary = {
  total: number;
  distinct_countries: number;
  by_nation: { nation: string; count: number; pct: number }[];
};

/** Live: nationality distribution for the 분포 대시보드 + home chart. */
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

/* ── static reference data ── */

export const NATION_DIST: { label: string; pct: number; color: string; valueColor?: string }[] = [
  { label: "중국", pct: 42, color: "var(--blue)" },
  { label: "베트남", pct: 28, color: "var(--green)" },
  { label: "우즈베키스탄", pct: 9, color: "var(--orange)" },
  { label: "몽골", pct: 7, color: "var(--purple)" },
  { label: "기타 19개국", pct: 14, color: "var(--slate-400)", valueColor: "var(--slate-500)" },
];

export const NATION_TREND = [
  { label: "2022", value: 16 },
  { label: "2023", value: 18 },
  { label: "2024", value: 20 },
  { label: "2025", value: 21 },
  { label: "2026", value: 23 },
];

export const NATION_ANALYSIS = [
  { nation: "중국", count: "356명", illegal: "1.1%", dropout: "4.8%", lang: "52%" },
  { nation: "베트남", count: "237명", illegal: "2.5%", dropout: "6.2%", lang: "31%" },
  { nation: "우즈베키스탄", count: "76명", illegal: "3.9%", dropout: "7.1%", lang: "22%" },
];

export const NATION_STATUS_TONE: Record<NationStatus, PillTone> = {
  재학: "green",
  휴학: "amber",
  졸업: "slate",
  제적: "red",
};
