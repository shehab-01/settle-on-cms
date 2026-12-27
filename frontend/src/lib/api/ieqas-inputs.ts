import type { AxiosRequestConfig } from "axios";

import { axiosInstance } from "@/lib/api/client";

/**
 * IEQAS v2.3 공시 대조 (WO-09, backend /ieqas/disclosures/*, /ieqas/school-names) and 보완 입력
 * (WO-18 / X-03, /ieqas/missing, /ieqas/supplement).
 */

/** Resolve 4xx (except 401, which the interceptor turns into a login redirect) so the body can be read. */
const readable = (s: number) => s < 500 && s !== 401;

const multipart: AxiosRequestConfig = { headers: { "Content-Type": undefined } as unknown as Record<string, string> };

type IeqasRecalc = { ok: boolean; verdict?: string; label?: string; error?: string };

function saveBlob(data: Blob, fileName: string) {
  const url = URL.createObjectURL(data);
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// ───────────── 공시 대조 ─────────────

export type DisclosureIndicator = "lang_enrolled" | "dropout";

export type CompareItem = {
  field: string;
  label: string;
  settleon: number | null;
  disclosure: number | null;
  diff: number | null;
  match: boolean;
};

export type DisclosureEvidence = {
  id: string;
  file_name: string;
  size_bytes: number;
  content_type: string;
  created_at: string | null;
};

export type CompareEntry = {
  status: "match" | "mismatch" | "missing" | "not_applicable";
  base_year?: number;
  items: CompareItem[];
  reason?: string | null;
  source?: "manual" | "import";
  source_file?: string | null;
  /** 언어 재학 only: 소명 전 ratio vs the ratio from the 공시 values */
  settleon_ratio?: string | null;
  disclosure_ratio?: string | null;
  evidence?: DisclosureEvidence[];
};

export type DisclosureCompareFull = Partial<Record<DisclosureIndicator, CompareEntry>>;

export type DisclosureImportRow = {
  id: string;
  file_name: string;
  file_kind: "4-1" | "4-2";
  school_level: "univ" | "college" | "grad" | "grad_univ";
  title_year: number;
  base_year: number;
  totals: Record<string, number>;
  matched_rows: Record<string, unknown>[];
  created_at: string;
  /** created_at in Korean time */
  datetime: string;
  /** its numbers are the 공시값 now; an import's own response leaves it out */
  in_use?: boolean;
};

/** 파일 검증 of a 공시 file (WO-R9): what it holds for this school and what 확정 would replace. */
export type DisclosurePreview = Pick<
  DisclosureImportRow,
  "file_name" | "file_kind" | "school_level" | "title_year" | "base_year" | "totals" | "matched_rows"
> & {
  current: { file_name: string; datetime: string; totals: Record<string, number> } | null;
  /** need the user's 확인 before 확정 */
  warnings: string[];
  notices: string[];
};

export const SCHOOL_LEVEL_LABEL: Record<DisclosureImportRow["school_level"], string> = {
  univ: "대학",
  college: "전문대학",
  grad: "대학원",
  grad_univ: "대학원대학",
};

export const FILE_KIND_LABEL: Record<DisclosureImportRow["file_kind"], string> = {
  "4-1": "4-바-1 언어능력",
  "4-2": "4-바-2 중도탈락",
};

export async function getCompare(): Promise<DisclosureCompareFull> {
  return (await axiosInstance.get<DisclosureCompareFull>("/ieqas/disclosures/compare")).data;
}

export async function getImports(): Promise<DisclosureImportRow[]> {
  return (await axiosInstance.get<DisclosureImportRow[]>("/ieqas/disclosures/imports")).data;
}

export type ImportOptions = { school_level?: string; title_year?: number; school_name?: string };

function importForm(file: File, opts: ImportOptions): FormData {
  const fd = new FormData();
  fd.append("file", file);
  if (opts.school_level) fd.append("school_level", opts.school_level);
  if (opts.title_year) fd.append("title_year", String(opts.title_year));
  if (opts.school_name) fd.append("school_name", opts.school_name);
  return fd;
}

export async function previewDisclosure(file: File, opts: ImportOptions = {}): Promise<DisclosurePreview> {
  return (await axiosInstance.post<DisclosurePreview>("/ieqas/disclosures/preview", importForm(file, opts), multipart)).data;
}

export async function importDisclosure(
  file: File,
  opts: ImportOptions = {},
  acknowledged = false,
): Promise<{ import: DisclosureImportRow; compare: DisclosureCompareFull; ieqas: IeqasRecalc }> {
  const fd = importForm(file, opts);
  if (acknowledged) fd.append("acknowledged", "true");
  return (await axiosInstance.post("/ieqas/disclosures/import", fd, multipart)).data;
}

export async function setMismatchReason(indicator: DisclosureIndicator, reason: string): Promise<DisclosureCompareFull> {
  return (await axiosInstance.patch<DisclosureCompareFull>(`/ieqas/disclosures/${indicator}/reason`, { reason })).data;
}

export async function uploadDisclosureEvidence(
  indicator: DisclosureIndicator,
  baseYear: number,
  file: File,
): Promise<DisclosureCompareFull> {
  const fd = new FormData();
  fd.append("base_year", String(baseYear));
  fd.append("file", file);
  return (await axiosInstance.post<DisclosureCompareFull>(`/ieqas/disclosures/${indicator}/evidence`, fd, multipart))
    .data;
}

export async function deleteDisclosureEvidence(id: string): Promise<DisclosureCompareFull> {
  return (await axiosInstance.delete<DisclosureCompareFull>(`/ieqas/disclosures/evidence/${id}`)).data;
}

export async function downloadDisclosureEvidence(f: DisclosureEvidence): Promise<void> {
  const res = await axiosInstance.get<Blob>(`/ieqas/disclosures/evidence/${f.id}`, { responseType: "blob" });
  saveBlob(res.data, f.file_name);
}

export const EVIDENCE_ACCEPT = ".pdf,.jpg,.jpeg,.png,.gif,.hwp,.hwpx,.doc,.docx,.xls,.xlsx,.zip";
export const EVIDENCE_MAX_MB = 20;

/** Typed-in 공시값. Values are counts; null leaves a cell empty. */
export type LangDisclosureInput = {
  title_year: number;
  base_year: number;
  enrolled_degree: number | null;
  enrolled_grad: number | null;
  topik_degree: number | null;
  topik_grad: number | null;
  english_track_degree: number | null;
  english_track_grad: number | null;
  english_country_degree: number | null;
  english_country_grad: number | null;
};

export type DropoutDisclosureInput = {
  title_year: number;
  base_year: number;
  enrolled: number | null;
  dropped: number | null;
  claimed_enrolled: number | null;
  claimed_dropped: number | null;
};

/** Stored 공시값 per indicator (latest base year), as GET /ieqas/disclosures returns them. */
export type StoredDisclosures = Partial<
  Record<DisclosureIndicator, (Record<string, number | string | null> & { base_year: number; title_year: number }) | null>
>;

export async function getDisclosures(): Promise<StoredDisclosures> {
  return (await axiosInstance.get<StoredDisclosures>("/ieqas/disclosures")).data;
}

/** The 422 of a pydantic body comes back as a list; turn it into one line. */
function detailText(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => (d as { msg?: string }).msg ?? "").filter(Boolean).join(", ") || fallback;
  return fallback;
}

export async function putDisclosure(
  indicator: DisclosureIndicator,
  body: LangDisclosureInput | DropoutDisclosureInput,
): Promise<{ ieqas: IeqasRecalc }> {
  const res = await axiosInstance.put(`/ieqas/disclosures/${indicator}`, body, { validateStatus: readable });
  if (res.status >= 400) throw new Error(detailText(res.data?.detail, "저장하지 못했습니다."));
  return res.data;
}

export type SchoolNames = { school: string; aliases: { alias: string; note: string | null }[] };

export async function getSchoolNames(): Promise<SchoolNames> {
  return (await axiosInstance.get<SchoolNames>("/ieqas/school-names")).data;
}

export async function putSchoolNames(rows: { alias: string; note?: string | null }[]): Promise<SchoolNames> {
  return (await axiosInstance.put<SchoolNames>("/ieqas/school-names", rows)).data;
}

// ───────────── 보완 입력 ─────────────

export type MissingSource = "1" | "6" | "9" | "10";

export type HiddenInput = {
  source: MissingSource;
  field: string;
  label: string;
  student_no: string | null;
  semester: string | null;
  program_id: string | null;
  value: string | number | boolean | null;
};

export type MissingRow = {
  source: MissingSource;
  field: string;
  student_no: string | null;
  semester: string | null;
  program_id: string | null;
  row_no: number | null;
  name: string | null;
  indicators: string[];
  indicator_labels: string[];
};

/** 저장한 항목 (WO-H4): a value typed here that the form's row still holds, as the form writes it */
export type SavedInput = {
  id: string;
  source: MissingSource;
  field: string;
  label: string;
  student_no: string | null;
  name: string | null;
  semester: string | null;
  program_id: string | null;
  value: string;
  saved_by: string | null;
  saved_at: string;
};

export type MissingAll = {
  count: number;
  by_indicator: Record<string, number>;
  items: MissingRow[];
  /** blank items that hold nothing back: 납부방식 (read as 완납), 복학일 of an early payment (read as 학적변동일) */
  optional: MissingRow[];
  saved: SavedInput[];
  /** "대상 아님": typed values whose row went away when an upload was undone (kept, not used) */
  hidden: HiddenInput[];
  /** source form → field → label, for the fields 보완 입력 can fill */
  fields: Record<string, Record<string, string>>;
};

export type SupplementItem = {
  source: MissingSource;
  field: string;
  value: string | number | boolean | null;
  student_no?: string | null;
  semester?: string | null;
  program_id?: string | null;
};

export type SupplementProblem = { index: number; message: string };

/** Thrown when the server refuses the batch (nothing applied); ``problems`` index into the items sent. */
export class SupplementRefused extends Error {
  problems: SupplementProblem[];
  constructor(message: string, problems: SupplementProblem[]) {
    super(message);
    this.problems = problems;
  }
}

export async function getMissingAll(): Promise<MissingAll> {
  return (await axiosInstance.get<MissingAll>("/ieqas/missing")).data;
}

/** "선택으로 되돌리기" (WO-H4): the row's own value counts again. */
export async function revertSupplement(id: string): Promise<MissingAll & { updated: number; ieqas: IeqasRecalc }> {
  return (await axiosInstance.delete(`/ieqas/supplement/${id}`)).data;
}

export async function postSupplement(items: SupplementItem[]): Promise<MissingAll & { updated: number; ieqas: IeqasRecalc }> {
  // 422 carries {message, problems}; read it here (the shared interceptor keeps only string details).
  const res = await axiosInstance.post("/ieqas/supplement", { items }, { validateStatus: readable });
  if (res.status === 422 && res.data?.detail && typeof res.data.detail === "object" && !Array.isArray(res.data.detail)) {
    const d = res.data.detail as { message?: string; problems?: SupplementProblem[] };
    throw new SupplementRefused(d.message ?? "저장하지 못했습니다.", d.problems ?? []);
  }
  if (res.status >= 400) throw new Error(detailText(res.data?.detail, "저장하지 못했습니다."));
  return res.data;
}
