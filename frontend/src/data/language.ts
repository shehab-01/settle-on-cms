import { seeded, pick, studentId, studentName, TOPIK } from "@/lib/seeded";
import { USE_MOCK, mock, axiosInstance } from "@/lib/api/client";

export type LangRow = {
  id: string;
  name: string;
  type: "신입생" | "재학생";
  isNew: boolean;
  current: string;
  required: string;
};

/** 언어능력 미달 249명, 신입/재학 혼합 (seed 6006). */
export function generateLangList(): LangRow[] {
  const rng = seeded(6006);
  const rows: LangRow[] = [];
  for (let i = 0; i < 249; i++) {
    const id = studentId(rng, i);
    const name = studentName(rng);
    const isNew = rng() < 0.6;
    const type = isNew ? "신입생" : "재학생";
    const current = "TOPIK " + pick(rng, TOPIK.slice(0, 3));
    const required = isNew ? "TOPIK 3급" : "TOPIK 4급";
    rows.push({ id, name, type, isNew, current, required });
  }
  return rows;
}

export async function getLangList(): Promise<LangRow[]> {
  if (USE_MOCK) return mock(generateLangList());
  return axiosInstance.get<LangRow[]>("/language/list").then((r) => r.data);
}

/** 연도별 충족률 추이. */
export const LANG_TREND = [
  { label: "2022", value: 28 },
  { label: "2023", value: 31 },
  { label: "2024", value: 34 },
  { label: "2025", value: 36 },
  { label: "2026", value: 38 },
];
