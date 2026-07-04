import { USE_MOCK, mock, axiosInstance } from "@/lib/api/client";
import {
  generateDropoutList,
  generateDropoutRiskList,
  type DropoutRow,
  type DropoutRiskRow,
} from "@/data/dropout";

export async function getDropoutList(): Promise<DropoutRow[]> {
  if (USE_MOCK) return mock(generateDropoutList());
  return axiosInstance.get<DropoutRow[]>("/dropout/list").then((r) => r.data);
}

export async function getDropoutRiskList(): Promise<DropoutRiskRow[]> {
  if (USE_MOCK) return mock(generateDropoutRiskList());
  return axiosInstance.get<DropoutRiskRow[]>("/dropout/risk").then((r) => r.data);
}
