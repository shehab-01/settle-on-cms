import { axiosInstance } from "@/lib/api/client";

export type LangRow = {
  id: string;
  name: string;
  type: "신입생" | "재학생";
  isNew: boolean;
  dept: string;
  reason: string; // why the student does not count (SettleOn 확인 사항)
  hasScore: boolean; // sat a test below the standard (vs. no usable score)
};

export async function getLangList(): Promise<LangRow[]> {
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
