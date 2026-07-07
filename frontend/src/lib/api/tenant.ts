import { axiosInstance } from "@/lib/api/client";

/**
 * Tenant baseline (대학 기준 설정) — the Rule Engine anchor. This endpoint exists
 * on the backend, so there is NO USE_MOCK branch (like upload.ts).
 *
 *   getTenantConfig    → GET  /tenant/config
 *   updateTenantConfig → PUT  /tenant/config  (also recalcs every indicator)
 */

export type SchoolType = "4YEAR" | "COLLEGE" | "GRAD_SCHOOL";
export type CertStatus = "CERTIFIED" | "NOT_CERTIFIED";
export type Region = "METRO" | "NON_METRO";

export type TenantConfig = {
  slug: string;
  name: string;
  school_type: SchoolType;
  certification_status: CertStatus;
  region: Region;
  enrollment_count: number;
  domestic_avg_net_tuition: number | null;
  /** 신입 유학생 수 (직전 2학기+당해 1학기 신·편입) — 공인언어능력(신입) 분모 */
  new_student_count: number | null;
  /** 평가연도 (기준 미설정 시 서버 기본값) */
  eval_year: number | null;
  /** uploaded roster size — for the "명단 기준으로 채우기" hint (not the denominator) */
  student_count: number;
};

export type TenantConfigUpdate = Partial<Omit<TenantConfig, "slug">>;

export type UpdateConfigResult = {
  config: TenantConfig;
  recalculated: { indicator: string; ok: boolean; error?: string }[];
  summary: unknown;
};

export async function getTenantConfig(): Promise<TenantConfig> {
  const res = await axiosInstance.get<TenantConfig>("/tenant/config");
  return res.data;
}

export async function updateTenantConfig(
  body: TenantConfigUpdate,
): Promise<UpdateConfigResult> {
  const res = await axiosInstance.put<UpdateConfigResult>("/tenant/config", body);
  return res.data;
}

/** Destructive — wipe this tenant's uploaded + computed data (keeps baseline). */
export async function resetTenantData(): Promise<{
  reset: boolean;
  deleted: Record<string, number>;
}> {
  const res = await axiosInstance.post("/admin/reset", null, {
    params: { confirm: "yes" },
  });
  return res.data;
}

// ── Korean label <-> enum maps (the select options are Korean) ────────────────

export const SCHOOL_LABELS: Record<SchoolType, string> = {
  "4YEAR": "4년제",
  COLLEGE: "전문대",
  GRAD_SCHOOL: "대학원대학",
};
export const CERT_LABELS: Record<CertStatus, string> = {
  CERTIFIED: "인증유지대학",
  NOT_CERTIFIED: "미인증대학",
};
export const REGION_LABELS: Record<Region, string> = {
  METRO: "수도권",
  NON_METRO: "비수도권",
};

export const SCHOOL_ENUM = invert(SCHOOL_LABELS) as Record<string, SchoolType>;
export const CERT_ENUM = invert(CERT_LABELS) as Record<string, CertStatus>;
export const REGION_ENUM = invert(REGION_LABELS) as Record<string, Region>;

function invert(m: Record<string, string>): Record<string, string> {
  return Object.fromEntries(Object.entries(m).map(([k, v]) => [v, k]));
}
