import { axiosInstance } from "@/lib/api/client";
import type { AxiosRequestConfig } from "axios";

/**
 * Upload service — talks to the FastAPI upload pipeline. These endpoints exist
 * and are proven, so there is NO USE_MOCK branch here (unlike read services).
 *
 *   forms    → GET  /uploads/forms             (official v2.3 forms: columns, wide columns)
 *   template → GET  /uploads/{slug}/template   (blank official form, xlsx)
 *   validate → POST /uploads/{slug}/validate  (preview: counts, row results, 집계 대조, mapping)
 *   mapping  → POST /uploads/{slug}/mapping   (열 연결 저장: used for files with the same headers)
 *   errors   → POST /uploads/{slug}/errors    (오류 행 내려받기, xlsx)
 *   commit   → POST /uploads/{slug}/commit    (replace the form's data + v2.3 recalc)
 *   history  → GET  /uploads/history
 *   undo     → GET  /uploads/undo (preview), POST /uploads/undo   (the year's last upload)
 *
 * Every slug but "visa" is an official form (1)(2)(4)–(9) of IEQAS v2.3; "visa" keeps the old merge upload,
 * whose responses lack the official-only fields (marked optional below).
 *
 * The template dropdown on the screen uses UPLOAD_TYPES (index-ordered). The
 * backend keys on slugs, so index i in UPLOAD_TYPES maps to UPLOAD_SLUGS[i].
 *
 * The order is the upload order, so a school can go top to bottom: (1) first (every other form checks its
 * 학번 against it), and (9) 운영현황 just before (7) 이수 (form (7) rejects a 프로그램ID not in (9)).
 */
export const UPLOAD_SLUGS = [
  "student-info", // (1) 학생 기본정보
  "topik", // (2) 공인언어능력
  "visa", // (3) 체류만료일·비자
  "attendance", // (4) 출석률
  "illegal-stay", // (5) 불법체류 확인
  "tuition", // (6) 등록금·장학금
  "law-session", // (9) 한국법령교육 운영현황 (차수·필수주제): before (7)
  "law-education", // (7) 한국법령교육 이수
  "dropout", // (8) 중도탈락 소명자
] as const;

export type UploadSlug = (typeof UPLOAD_SLUGS)[number];

export function slugForIndex(index: number): UploadSlug | undefined {
  return UPLOAD_SLUGS[index];
}

/** Slugs of the official v2.3 forms (all but the visa upload). */
export function isOfficialSlug(slug: string): boolean {
  return slug !== "visa";
}

export type OfficialFormColumn = {
  key: string;
  header: string;
  required: boolean;
  help: string;
  /** when a column without * is required (WO-H11) */
  note: string;
  choices: string[];
};

export type OfficialForm = {
  code: string;
  slug: UploadSlug;
  title: string;
  description: string;
  columns: OfficialFormColumn[];
  wide_columns: { key: string; header: string; of: string }[];
  amount_basis: boolean;
  /** forms to upload before this one, by number (WO-H13) */
  after: string[];
};

export async function getOfficialForms(): Promise<OfficialForm[]> {
  const res = await axiosInstance.get<OfficialForm[]>("/uploads/forms");
  return res.data;
}

export type ValidateError = { row: number; field: string; message: string };

/** One column of the uploaded file: its name (two header lines joined with " › ") and one value, if it has any. */
export type MappingColumn = { index: number; header: string; samples: string[] };

/** One template field and the file column it is currently matched to. */
export type MappingField = {
  field: string;
  label: string;
  required: boolean;
  kind: string;
  matched: number | null;
  /** WO-H9: missing | doubt | shared | recommended are what "확인 필요 N" counts */
  state: "ok" | "none" | "missing" | "doubt" | "shared" | "recommended";
  message: string;
  /** the file column to recommend */
  suggest: number | null;
};

/** Column-mapping context returned by /validate — feeds the mapping editor. */
export type MappingBlock = {
  /** 확인 필요 N */
  checks: number;
  header_row: number;
  fingerprint: string;
  profile_applied: boolean;
  columns: MappingColumn[];
  /** the file's first rows, as text (WO-M1) */
  preview_rows: { row: number; cells: string[] }[];
  fields: MappingField[];
  /** official forms: the file is read with two semesters per row (To-학기 columns mapped) */
  wide?: boolean;
};

/** field -> column index (null = explicitly unmapped). */
export type ColumnMapping = Record<string, number | null>;

/** 미입력 (WO-18): a blank required item; the row is kept and its indicator shows 확정 불가 until filled in. */
export type RowResult = "정상" | "경고" | "오류" | "미입력" | "집계 제외" | "소명자";

export type ValidatedRow = {
  row: number;
  label: string;
  result: RowResult;
  cells: Record<string, string | null>;
  messages: string[];
};

export type AggregateItem = {
  key: string;
  label: string;
  entered: number | null;
  computed: number;
  diff: number | null;
};

/** 집계 대조: the school's own totals against the roster recount (forms 6 and 7). */
export type AggregateBlock = {
  items: AggregateItem[];
  differences: number;
  reason: string | null;
  entered: boolean;
};

export type AmountBasis = "billed" | "paid";

/** ``amount_confirmed``: the header of a 납입액/납부액 column the user confirmed as 감면 전 고지액 (WO-V8). */
export type UploadOptions = {
  amount_basis?: AmountBasis;
  amount_confirmed?: string;
  /** the semesters of a From·To file that has no semester column (WO-M2) */
  term_from?: string;
  term_to?: string;
};

export type TermsBlock = { from: string; to: string; choices: { value: string; label: string }[] };

export type ValidateResult = {
  template: string;
  total: number;
  valid: number;
  error: number;
  preview: { insert: number; update: number; delete?: number };
  errors: ValidateError[];
  mapping: MappingBlock;
  // official forms only
  form?: string;
  title?: string;
  warning?: number;
  missing?: number;
  excluded?: number;
  columns?: { key: string; header: string }[];
  rows?: ValidatedRow[];
  notices?: string[];
  aggregate?: AggregateBlock | null;
  options?: UploadOptions;
  /** the 고지액 column is named 납입액/납부액, so its meaning must be confirmed (WO-V8) */
  amount_check?: { header: string; confirmed: boolean } | null;
  /** set when the file has two semesters per row but does not name them (WO-M2) */
  terms?: TermsBlock | null;
  can_confirm?: boolean;
  blockers?: string[];
  replace?: ReplaceNotice | null;
  /** WO-H10: the form this file looks like, when it is not the chosen one */
  other_form?: { slug: UploadSlug; name: string; matched: number; columns: number; chosen: string; chosen_matched: number } | null;
  /** WO-H13: forms to upload before this one */
  first?: { form: string; slug: UploadSlug; message: string; detail: string; blocks: boolean }[];
};

/** What 확정 replaces (WO-U1) and the warnings that need the checkbox (WO-U1, U2). */
export type ReplaceNotice = {
  kind: "students" | "rows" | "language";
  existing: number;
  incoming: number;
  summary: string;
  warnings: string[];
  needs_ack: boolean;
  /** shown before 확정, no checkbox: 빈칸 N건이 기본값으로 처리됨 */
  notices?: string[];
  same_as: { datetime: string; uploader: string } | null;
  /** wireframe 14: 현재 적용 중 / 새 파일 */
  file_name: string;
  current: { file_name: string; datetime: string } | null;
  students: [number, number] | null;
  deleted_students?: { student_no: string; name: string }[];
  deleted?: number;
  linked_records?: number;
  manual_claims?: number;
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

/** The v2.3 recalculation run after a confirm (see api/services/ieqas_recalc.recalculate_quietly). */
export type IeqasRecalc = { ok: boolean; verdict?: string; label?: string; error?: string };

export type CommitResult = {
  batch_id: string;
  type: string;
  uploader: string;
  datetime: string;
  total: string;
  success: string;
  error: string;
  recalc: RecalcBlock | null;
  // official forms only
  form?: string;
  replaced?: { insert: number; update: number; delete: number };
  ieqas?: IeqasRecalc;
};

export type UploadHistoryRow = {
  datetime: string;
  type: string;
  uploader: string;
  /** "" for uploads from before the name was kept */
  file: string;
  total: string;
  success: string;
  error: string;
  /** 현재 적용 중 | 대체됨 | 취소됨 | 병합 반영 | 이전 방식 (병합) (WO-U4, U5) */
  status: string;
  /** the last upload of the year: "이 업로드 취소" */
  can_undo: boolean;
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

/** What validate, commit and the error-row download send besides the file. */
export type UploadRequest = {
  options?: UploadOptions;
  /** 집계 대조: the school's own values by item key (empty = not entered) */
  aggregate?: Record<string, number | null>;
  aggregateReason?: string;
};

function fileForm(file: File, req: UploadRequest = {}): FormData {
  const fd = new FormData();
  fd.append("file", file);
  if (req.options && Object.keys(req.options).length > 0) {
    fd.append("options", JSON.stringify(req.options));
  }
  const entered = Object.fromEntries(
    Object.entries(req.aggregate ?? {}).filter(([, v]) => v !== null && !Number.isNaN(v)),
  );
  if (Object.keys(entered).length > 0) fd.append("aggregate", JSON.stringify(entered));
  if (req.aggregateReason?.trim()) fd.append("aggregate_reason", req.aggregateReason.trim());
  return fd;
}

export async function validateUpload(
  slug: string,
  file: File,
  req: UploadRequest = {},
): Promise<ValidateResult> {
  const res = await axiosInstance.post<ValidateResult>(
    `/uploads/${slug}/validate`,
    fileForm(file, req),
    multipartConfig(),
  );
  return res.data;
}

/** "저장하고 적용" (WO-H8): from now on a file with these headers is connected this way. */
export async function saveColumnMapping(slug: string, fingerprint: string, mapping: ColumnMapping): Promise<void> {
  await axiosInstance.post(`/uploads/${slug}/mapping`, { fingerprint, mapping });
}

export type CommitOptions = UploadRequest & {
  /** the 검증 warnings were seen (the server refuses a warned upload without it) */
  acknowledged?: boolean;
};

export async function commitUpload(
  slug: string,
  file: File,
  options: CommitOptions = {},
): Promise<CommitResult> {
  const fd = fileForm(file, options);
  if (options.acknowledged) fd.append("acknowledged", "true");
  const res = await axiosInstance.post<CommitResult>(
    `/uploads/${slug}/commit`,
    fd,
    multipartConfig(),
  );
  return res.data;
}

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

/** The blank official form, generated by the server from the form definition. */
export async function downloadTemplate(slug: string, fileName: string): Promise<void> {
  const res = await axiosInstance.get<Blob>(`/uploads/${slug}/template`, { responseType: "blob" });
  saveBlob(res.data, fileName);
}

/** 오류 행 내려받기: the file's error rows, as uploaded, with the messages. */
export async function downloadErrorRows(
  slug: string,
  file: File,
  req: UploadRequest,
  fileName: string,
): Promise<void> {
  const res = await axiosInstance.post<Blob>(`/uploads/${slug}/errors`, fileForm(file, req), {
    ...multipartConfig(),
    responseType: "blob",
  });
  saveBlob(res.data, fileName);
}

export async function getUploadHistory(): Promise<UploadHistoryRow[]> {
  const res = await axiosInstance.get<UploadHistoryRow[]>("/uploads/history");
  return res.data;
}

/** What undoing the year's last upload would change (WO-U5); the texts come from the server. */
export type UndoPreview = {
  batch_id: string;
  form: string;
  file_name: string;
  datetime: string;
  uploader: string;
  /** the upload whose data comes back; null when there was none (or the visa file, which merges) */
  previous: { file_name: string; datetime: string } | null;
  now: number;
  back: number;
  unit: string;
  summary: string;
  lines: string[];
  hidden: { claims: number; supplements: number; student_nos: string[] };
};

export async function getUndoPreview(): Promise<UndoPreview> {
  return (await axiosInstance.get<UndoPreview>("/uploads/undo")).data;
}

/** "이 업로드 취소": `batchId` is the previewed upload, so a newer one is never undone unseen. */
export async function undoUpload(batchId: string): Promise<UndoPreview & { ieqas?: { ok?: boolean; error?: string } }> {
  return (await axiosInstance.post("/uploads/undo", { batch_id: batchId })).data;
}

/** Korean labels for the recalc block shown after commit. */
export const INDICATOR_KR: Record<string, string> = {
  ILLEGAL_STAY: "불법체류율",
  DROPOUT_RATE: "중도탈락률",
  KOREAN_LAW_EDU: "한국법령이수율",
  TUITION_BURDEN: "등록금부담률",
  LANGUAGE: "공인언어능력",
};
