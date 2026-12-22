import { axiosInstance } from "@/lib/api/client";

export type TuitionRow = {
  id: string;
  name: string;
  nation: string;
  semester: string;    // "2025-2"
  paid: number;        // 고지액 (없으면 납입액), 만원
  scholarship: number; // 만원
  burden: number;      // 실부담률 %
};

export async function getTuitionList(): Promise<TuitionRow[]> {
  return axiosInstance.get<TuitionRow[]>("/tuition/list").then((r) => r.data);
}
