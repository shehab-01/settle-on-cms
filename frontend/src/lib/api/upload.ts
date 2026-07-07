import { axiosInstance } from "@/lib/api/client";
import type { AxiosRequestConfig } from "axios";

/**
 * Upload service — talks to the FastAPI upload pipeline. These endpoints exist
 * and are proven, so there is NO USE_MOCK branch here (unlike read services).
 *
 *   validate → POST /uploads/{slug}/validate  (preview: counts + row errors)
 *   commit   → POST /uploads/{slug}/commit    (upsert-by-학번 + recalc)
 *   history  → GET  /uploads/history
 *
 * The template dropdown on the screen uses UPLOAD_TYPES (index-ordered). The
 * backend keys on slugs, so index i in UPLOAD_TYPES maps to UPLOAD_SLUGS[i].
 */
export const UPLOAD_SLUGS = [
  "student-info", // (1) 학생 기본정보
  "topik", // (2) 공인언어능력
  "visa", // (3) 체류만료일·비자
  "attendance", // (4) 출석률
  "illegal-stay", // (5) 불법체류 확인
  "tuition", // (6) 등록금·장학금
  "law-education", // (7) 한국법령교육 이수
  "dropout", // (8) 중도탈락 현황
  "law-session", // (9) 한국법령교육 운영현황 (차수·필수주제)
] as const;

export type UploadSlug = (typeof UPLOAD_SLUGS)[number];

export function slugForIndex(index: number): UploadSlug | undefined {
  return UPLOAD_SLUGS[index];
}

export type ValidateError = { row: number; field: string; message: string };

/** One column detected in the uploaded file (with up to 3 sample values). */
export type MappingColumn = { index: number; header: string; samples: string[] };

/** One template field and the file column it is currently matched to. */
export type MappingField = {
  field: string;
  label: string;
  required: boolean;
  kind: string;
  matched: number | null;
};

/** Column-mapping context returned by /validate — feeds the mapping editor. */
export type MappingBlock = {
  header_row: number;
  fingerprint: string;
  profile_applied: boolean;
  columns: MappingColumn[];
  fields: MappingField[];
};

/** field -> column index (null = explicitly unmapped). */
export type ColumnMapping = Record<string, number | null>;

export type ValidateResult = {
  template: string;
  total: number;
  valid: number;
  error: number;
  preview: { insert: number; update: number };
  errors: ValidateError[];
  mapping: MappingBlock;
};

export type RecalcSub = {
  applicant_type: string | null;
  numerator: number;
  denominator: number;
  calculated_value: string;
  passed: boolean;
};

export type RecalcBlock = {
  indicator: string;
  eval_year: number;
  numerator?: number;
  denominator?: number;
  calculated_value?: string;
  passed?: boolean;
  risk_status?: string | null;
  sub_results?: RecalcSub[];
};

export type CommitResult = {
  batch_id: string;
  type: string;
  uploader: string;
  datetime: string;
  total: string;
  success: string;
  error: string;
  recalc: RecalcBlock | null;
};

export type UploadHistoryRow = {
  datetime: string;
  type: string;
  uploader: string;
  total: string;
  success: string;
  error: string;
};

/**
 * The shared axiosInstance defaults to `Content-Type: application/json`. For a
 * FormData body we must clear that so the browser sets `multipart/form-data`
 * WITH the boundary. Setting the header to undefined removes the default and
 * lets axios auto-detect the FormData body.
 */
function multipartConfig(): AxiosRequestConfig {
  return { headers: { "Content-Type": undefined } as unknown as Record<string, string> };
}

function fileForm(file: File, mapping?: ColumnMapping | null): FormData {
  const fd = new FormData();
  fd.append("file", file);
  if (mapping && Object.keys(mapping).length > 0) {
    fd.append("mapping", JSON.stringify(mapping));
  }
  return fd;
}

export async function validateUpload(
  slug: string,
  file: File,
  mapping?: ColumnMapping | null,
): Promise<ValidateResult> {
  const res = await axiosInstance.post<ValidateResult>(
    `/uploads/${slug}/validate`,
    fileForm(file, mapping),
    multipartConfig(),
  );
  return res.data;
}

export type CommitOptions = {
  mapping?: ColumnMapping | null;
  saveMapping?: boolean;
  mappingName?: string;
};

export async function commitUpload(
  slug: string,
  file: File,
  options: CommitOptions = {},
): Promise<CommitResult> {
  const fd = fileForm(file, options.mapping);
  if (options.saveMapping) {
    fd.append("save_mapping", "true");
    if (options.mappingName) fd.append("mapping_name", options.mappingName);
  }
  const res = await axiosInstance.post<CommitResult>(
    `/uploads/${slug}/commit`,
    fd,
    multipartConfig(),
  );
  return res.data;
}

export async function getUploadHistory(): Promise<UploadHistoryRow[]> {
  const res = await axiosInstance.get<UploadHistoryRow[]>("/uploads/history");
  return res.data;
}

/** Korean labels for the recalc block shown after commit. */
export const INDICATOR_KR: Record<string, string> = {
  ILLEGAL_STAY: "불법체류율",
  DROPOUT_RATE: "중도탈락률",
  KOREAN_LAW_EDU: "한국법령이수율",
  TUITION_BURDEN: "등록금부담률",
  LANGUAGE: "공인언어능력",
};
