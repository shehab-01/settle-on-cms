import { seeded, pick, ri, studentId, studentName, NATIONS } from "@/lib/seeded";
import { USE_MOCK, mock, axiosInstance } from "@/lib/api/client";

export type TuitionRow = {
  id: string;
  name: string;
  nation: string;
  paid: number;
  scholarship: number;
  burden: number;
};

/** 장학금 과다수혜자 18명, 실부담률 30% 미만 (seed 4004). */
export function generateTuitionList(): TuitionRow[] {
  const rng = seeded(4004);
  const rows: TuitionRow[] = [];
  for (let i = 0; i < 18; i++) {
    const id = studentId(rng, i);
    const name = studentName(rng);
    const nation = pick(rng, NATIONS);
    const paid = ri(rng, 80, 260);
    const scholarship = ri(rng, paid - Math.floor(paid * 0.3), paid - 10);
    const burden = Math.round(((paid - scholarship) / paid) * 100);
    rows.push({ id, name, nation, paid, scholarship, burden: Math.min(burden, 29) });
  }
  return rows;
}

export async function getTuitionList(): Promise<TuitionRow[]> {
  if (USE_MOCK) return mock(generateTuitionList());
  return axiosInstance.get<TuitionRow[]>("/tuition/list").then((r) => r.data);
}
