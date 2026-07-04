import { seeded, pick, ri, studentId, studentName, NATIONS } from "@/lib/seeded";
import { USE_MOCK, mock, axiosInstance } from "@/lib/api/client";

export type LaweduRow = {
  id: string;
  name: string;
  nation: string;
  noticeDate: string;
};

/** 한국법령 미이수 237명 (seed 5005). */
export function generateLaweduList(): LaweduRow[] {
  const rng = seeded(5005);
  const rows: LaweduRow[] = [];
  for (let i = 0; i < 237; i++) {
    const id = studentId(rng, i);
    const name = studentName(rng);
    const nation = pick(rng, NATIONS);
    const noticeDate = "2026.0" + ri(rng, 4, 6) + "." + String(ri(rng, 1, 28)).padStart(2, "0");
    rows.push({ id, name, nation, noticeDate });
  }
  return rows;
}

export async function getLaweduList(): Promise<LaweduRow[]> {
  if (USE_MOCK) return mock(generateLaweduList());
  return axiosInstance.get<LaweduRow[]>("/law-education/list").then((r) => r.data);
}
