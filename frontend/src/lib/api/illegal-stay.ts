import { axiosInstance } from "@/lib/api/client";
import type { PillTone } from "@/components/common/pill";
import type { IllegalRiskRow } from "@/data/illegal-stay";

/**
 * 불법체류 위험군 명단 — now live. The backend (/illegal-stay/risk) already
 * returns IllegalRiskRow[] (confirmed overstays red + near-expiry amber, each
 * with a {label, tone} status pill), so no mapping is needed.
 *
 * USE_MOCK stays true globally; this endpoint is flipped by removing its mock
 * branch. generateIllegalRiskList in @/data/illegal-stay is kept for reference.
 */
export async function getIllegalRiskList(): Promise<IllegalRiskRow[]> {
  return axiosInstance.get<IllegalRiskRow[]>("/illegal-stay/risk").then((r) => r.data);
}

/** 신고 처리: one row per form (5) 불법체류 확인 record; the step comes from the student's 학적상태. */
export type IllegalReportRow = {
  id: string;
  name: string;
  nation: string;
  confirmedDate: string;
  staff: string;
  status: { label: string; tone: PillTone };
};

export async function getIllegalReport(): Promise<IllegalReportRow[]> {
  return axiosInstance.get<IllegalReportRow[]>("/illegal-stay/report").then((r) => r.data);
}
