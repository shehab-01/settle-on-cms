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
  // ── IEQAS v2.3 (WO-01) ──
  track: "new" | "monitoring" | "survey";
  /** 본교 / 분교, on the cover of the 보고서 */
  campus: "main" | "branch";
  /** 시·도; 수도권 is derived from it (rule REGION_CAPITAL) */
  sido: string | null;
  is_capital: boolean;
  /** 등록금 기준일: option1 = 25-2 10.1 / 26-1 4.1, option2 = 12.31 / 6.30 */
  tuition_basis_option: "option1" | "option2";
  /** 법령교육 기준일: option1 = '25.4.1 재학 · 25.3.1~26.2.28, option2 = '26.4.1 · 26.3.1~26.8.31 */
  law_basis_option: "option1" | "option2";
  law_exclude_leavers: boolean;
  new_teps_basis: "form_326" | "table_202";
  /** 재적 외국인학생 수 (4.1 기준) */
  enrolled_foreign_count: number | null;
  /** 전체 유학생 수 (공시 4-바-2 총계 A): 중도탈락 규모 구간 */
  total_foreign_count: number | null;
  /** 신입 유학생 수 직접 입력 (학위과정 / 학위과정(대학원)); null = 명단 인원 */
  new_foreign_override_degree: number | null;
  new_foreign_override_grad: number | null;
  /** 불법체류자 수 (법무부 통보, 참고용) */
  illegal_stay_count_official: number | null;
  video30_rule_exists: boolean | null;
  video30_rule_text: string | null;
  sido_choices: string[];
};

export type TenantConfigUpdate = Partial<Omit<TenantConfig, "slug" | "is_capital" | "sido_choices" | "student_count">>;

export type UpdateConfigResult = {
  config: TenantConfig;
  ieqas?: { ok: boolean; verdict?: string; label?: string; error?: string };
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

export type YearInfo = {
  year: number;
  /** current = the school's 평가연도; draft = the next year's 초안;
   * input = another year with its own data; not_started = a past year it could enter */
  state: "current" | "draft" | "input" | "not_started";
  track: TenantConfig["track"] | null;
  /** 마감: read-only */
  closed: boolean;
};
export type Years = {
  current: number;
  years: YearInfo[];
  /** the year 새 연도 시작 would make a 초안 of, with the 재학생 it takes over; null while there is one */
  next: { year: number; students: number } | null;
};

/** The years of the 평가연도 selector, newest first (WO-Y1). */
export async function getYears(): Promise<Years> {
  return (await axiosInstance.get<Years>("/tenant/years")).data;
}

/** Start entering a past year on the track it applied for (WO-Y3), or the next one as a 초안 (WO-Y6). */
export async function startYear(
  body: { year: number } & Pick<TenantConfig, "track"> &
    Partial<Pick<TenantConfig, "tuition_basis_option" | "law_basis_option">>,
): Promise<Years> {
  return (await axiosInstance.post<Years>("/tenant/years", body)).data;
}

/** The 초안 becomes the school's current 평가연도 (WO-Y9). */
export async function promoteYear(year: number, acknowledged: string[]): Promise<Years> {
  return (await axiosInstance.post<Years>(`/tenant/years/${year}/promote`, { acknowledged })).data;
}

/** 초안 삭제 (WO-Y10); the server backs it up first. */
export async function deleteDraft(year: number): Promise<Years> {
  return (await axiosInstance.delete<Years>(`/tenant/years/${year}`)).data;
}

/** 점검 before a 마감 or a 승격 (WO-R2): a `required` item must be 0, a `warning` only has to be ticked. */
export type YearCheckItem = {
  key: string;
  level: "required" | "warning";
  label: string;
  unit: string;
  count: number;
  href: string;
  parts: { label: string; count: number; href: string }[];
};
export type YearCheck = { year: number; draft: boolean; ready: boolean; items: YearCheckItem[] };

/** One 마감 차수 of a year. */
export type YearClosing = {
  id: string;
  year: number;
  round: number;
  closed_at: string;
  closed_by: string | null;
  reopened_at: string | null;
  reopened_by: string | null;
  reopen_reason: string | null;
  track: TenantConfig["track"];
  label: string;
  size_bytes: number;
};

export async function checkYear(year: number): Promise<YearCheck> {
  return (await axiosInstance.get<YearCheck>(`/tenant/years/${year}/check`)).data;
}

export async function closeYear(year: number, acknowledged: string[]): Promise<Years> {
  return (await axiosInstance.post<Years>(`/tenant/years/${year}/close`, { acknowledged })).data;
}

export async function reopenYear(year: number, reason: string): Promise<Years> {
  return (await axiosInstance.post<Years>(`/tenant/years/${year}/reopen`, { reason })).data;
}

export async function getClosings(): Promise<YearClosing[]> {
  return (await axiosInstance.get<YearClosing[]>("/tenant/years/closings")).data;
}

export async function downloadClosing(c: YearClosing): Promise<void> {
  const res = await axiosInstance.get<Blob>(`/tenant/years/closings/${c.id}/copy`, { responseType: "blob" });
  saveBlob(res.data, `settleon-${c.year}-closing-${c.round}.json.gz`);
}

export function saveBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/** Destructive — wipe this tenant's uploaded + computed data (keeps baseline). */
export type TenantBackup = {
  id: string;
  reason: string;
  created_at: string | null;
  size_bytes: number;
  sha256: string;
  table_counts: Record<string, number>;
  rows: number;
};

/** 데이터 초기화 미리보기: rows a reset would delete per table, and the backups already taken (school admin). */
export async function getResetPreview(): Promise<{ counts: Record<string, number>; backups: TenantBackup[] }> {
  return (await axiosInstance.get("/admin/reset/preview")).data;
}

/** 데이터 초기화: the admin's password again and the word 초기화; the server backs up first, then deletes. */
export async function resetTenantData(password: string, confirm: string): Promise<{
  reset: boolean;
  deleted: Record<string, number>;
  backup: TenantBackup;
}> {
  return (await axiosInstance.post("/admin/reset", { password, confirm })).data;
}

export async function downloadTenantBackup(b: TenantBackup): Promise<void> {
  const res = await axiosInstance.get<Blob>(`/admin/backups/${b.id}`, { responseType: "blob" });
  saveBlob(res.data, `settleon-backup-${(b.created_at ?? "").slice(0, 19).replace(/[-:T]/g, "")}.json.gz`);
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
