import { axiosInstance } from "@/lib/api/client";

export type LaweduRow = {
  id: string;
  name: string;
  nation: string;
  completed: boolean;
  reason: string; // "참여 기록 없음" or why a participation did not count
};

export async function getLaweduList(): Promise<LaweduRow[]> {
  return axiosInstance.get<LaweduRow[]>("/law-education/list").then((r) => r.data);
}
