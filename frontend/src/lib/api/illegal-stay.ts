import { USE_MOCK, mock, axiosInstance } from "@/lib/api/client";
import { generateIllegalRiskList, type IllegalRiskRow } from "@/data/illegal-stay";

export async function getIllegalRiskList(): Promise<IllegalRiskRow[]> {
  if (USE_MOCK) return mock(generateIllegalRiskList());
  return axiosInstance.get<IllegalRiskRow[]>("/illegal-stay/risk").then((r) => r.data);
}
