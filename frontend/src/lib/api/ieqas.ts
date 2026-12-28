import { axiosInstance } from "@/lib/api/client";

/**
 * IEQAS v2.3 results (backend /ieqas/*): the track verdict, each indicator 소명 전/후 in the official
 * form's cells, 대학 검토 값, 미입력 items and 공시 대조. Values keep the backend's text decimals
 * ("84.66") so nothing is re-rounded on screen.
 */

export type Track = "new" | "monitoring" | "survey";
export type IndicatorKey =
  | "illegal_stay"
  | "dropout"
  | "tuition"
  | "law_edu"
  | "lang_new"
  | "lang_enrolled"
  | "video30";
export type StageKey = "before" | "after";
export type Judgment = "met" | "not_met" | "poor" | "not_poor" | null;
export type ResultStatus = "ok" | "not_computable" | "excluded" | "missing_input";

export type MissingItem = {
  source: string;
  field: string;
  label: string;
  student_no: string | null;
  semester: string | null;
  program_id: string | null;
  row_no: number | null;
};

/** 대학 검토 값 of one stage: the reviewer's value and whether it equals SettleOn's (TRUE 여부). */
export type Review = {
  value: string;
  match: boolean | null;
  source: "manual" | "workbook";
  note: string | null;
  updated_at: string;
} | null;

export type Stage = {
  stage: StageKey;
  status: ResultStatus;
  ratio: string | null;
  numerator: string | number | null;
  denominator: string | number | null;
  judgment: Judgment;
  threshold: string | null;
  margin: string | null;
  unit: string | null;
  cells: Record<string, number | string>;
  warnings: string[];
  detail: Record<string, unknown> & {
    missing?: { count: number; /** form (6) blanks read by a default rule */ defaulted?: number; fields: { source: string; field: string; label: string; count: number }[]; items: MissingItem[] };
    provisional?: boolean;
    claims?: { total: number; counted: number; no_evidence: number; pending: number };
  };
  review: Review;
};

export type IndicatorSummary = {
  indicator: IndicatorKey;
  label: string;
  before: Stage | null;
  after: Stage | null;
};

export type VerdictItem = {
  key: string;
  label: string;
  state: "good" | "bad" | "missing" | "excluded" | "pending";
  judgment: Judgment;
  before: string | null;
  after: string | null;
  threshold: string | null;
  notes: string[];
  margin: string | null;
  unit: string | null;
  before_judgment: Judgment;
};

export type VerdictArea = {
  code: string;
  name: string;
  required: number;
  of: number;
  good: number;
  open: number;
  status: "met" | "not_met" | "pending";
  subs: (VerdictItem & { code: string; name: string })[];
};

export type VerdictValue =
  | "pass"
  | "fail"
  | "designated"
  | "not_designated"
  | "on_hold"
  | "fail_candidate"
  | "incomplete";

export type VerdictDetail = {
  track: Track;
  verdict: VerdictValue;
  label: string;
  basic: VerdictItem;
  items: VerdictItem[];
  counts: Record<string, number>;
  areas: VerdictArea[];
  warnings: string[];
  claims: { total: number; counted: number; pending: number; by_indicator: Record<string, unknown> };
};

export type Verdict = {
  eval_year: number;
  track: Track;
  verdict: VerdictValue;
  detail: VerdictDetail;
  computed_at: string | null;
  /** with ?track=: true when the track is not the school's own (calculated, not stored) */
  preview?: boolean;
  indicators?: IndicatorSummary[];
};

export type StudentInfo = {
  name: string;
  nationality: string;
  department: string;
  field_group: string;
  program_level: string | null;
  admission_term: string | null;
  entry_track: string | null;
  enrollment_status: string | null;
};

/** 소명 사유 and 메모 of a 등록금·법령교육 명단 row (WO-V2) */
export type RowClaimInfo = { claim_label?: string | null; claim_memo?: string | null };

export type TuitionRow = {
  row_no: number;
  student_no: string;
  semester: string;
  included_before: boolean;
  included_after: boolean;
  billed_amount: number;
  counted_scholarship: number;
  reasons: string[];
  warnings: string[];
  is_claim: boolean;
  missing: string[];
  paid_date: string | null;
  scholarship_amount: number;
  scholarship_paid_date: string | null;
} & RowClaimInfo;

export type LangRow = {
  student_no: string;
  column: "degree" | "grad";
  met_by: string | null;
  test: string | null;
  test_date: string | null;
  claim_code: number | null;
  claim_reason: string | null;
  counted_after: string | null;
  in_after: boolean;
  notes: string[];
  claim_status: string | null;
  claim_evidence: boolean;
  needs_evidence?: boolean;
  candidate: boolean;
};

export type DropoutClaimRow = {
  student_no: string;
  code: number;
  term: string | null;
  counted: boolean;
  has_evidence: boolean;
  needs_evidence?: boolean;
  notes: string[];
  other_reason: string | null;
};

export type LawProgram = {
  program_id: string;
  name: string;
  edu_date: string;
  minutes: number;
  topic_required_included: boolean;
  qualifies: boolean;
  reasons: string[];
  count_before: number;
  count_after: number;
  topic: string;
};

export type LawAttendance = {
  row_no: number;
  student_no: string;
  program_id: string;
  completed: boolean;
  is_claim: boolean;
  counted_before: boolean;
  counted_after: boolean;
  reasons: string[];
  /** counted by its 소명 사유, not by the program */
  direct?: boolean;
  has_row?: boolean;
  /** 증빙 필요 (WO-R1) */
  needs_evidence?: boolean;
} & RowClaimInfo;

export type IndicatorDetail<Row = unknown> = {
  indicator: IndicatorKey;
  label: string;
  before: Stage;
  after: Stage;
  rows?: Row[];
  programs?: LawProgram[];
  attendance?: LawAttendance[];
  population?: string[];
  excluded_leavers?: string[];
  /** form (1) values of the 명단 students; optional so a reply without it cannot break a screen */
  students?: Record<string, StudentInfo>;
  /** 언어: the accepted English scores as the rules hold them (WO-V6) */
  english_scores?: { test: string; minimum: string; period: string }[];
};

export type MissingList = {
  count: number;
  by_indicator: Record<string, number>;
  items: (MissingItem & { name: string; indicators: string[]; indicator_labels: string[] })[];
};

export type CompareStatus = "match" | "mismatch" | "missing" | "not_applicable";
export type DisclosureCompare = Record<string, { status: CompareStatus; reason?: string | null }>;

export async function getVerdict(track?: Track): Promise<Verdict> {
  const res = await axiosInstance.get<Verdict>("/ieqas/verdict", { params: track ? { track } : undefined });
  return res.data;
}

export async function getIndicators(): Promise<IndicatorSummary[]> {
  return (await axiosInstance.get<IndicatorSummary[]>("/ieqas/indicators")).data;
}

export async function getIndicator<Row = unknown>(key: IndicatorKey): Promise<IndicatorDetail<Row>> {
  return (await axiosInstance.get<IndicatorDetail<Row>>(`/ieqas/indicators/${key}`)).data;
}

/** Save (or, with an empty value, clear) one 대학 검토 값; returns the indicator detail. */
export async function putReview<Row = unknown>(
  key: IndicatorKey,
  stage: StageKey,
  value: string,
  note?: string | null,
): Promise<IndicatorDetail<Row>> {
  const res = await axiosInstance.put<IndicatorDetail<Row>>(`/ieqas/indicators/${key}/review`, {
    stage,
    value: value.trim() === "" ? null : value.trim(),
    note: note ?? null,
  });
  return res.data;
}

export async function getMissing(): Promise<MissingList> {
  return (await axiosInstance.get<MissingList>("/ieqas/missing")).data;
}

export async function getDisclosureCompare(): Promise<DisclosureCompare> {
  return (await axiosInstance.get<DisclosureCompare>("/ieqas/disclosures/compare")).data;
}

export async function recalculate(): Promise<Verdict> {
  return (await axiosInstance.post<Verdict>("/ieqas/recalculate")).data;
}

// ───────────── 내국인 집계 · 학과 → 계열 ─────────────

export type DomesticRow = {
  semester: string;
  label?: string;
  student_count: number | null;
  tuition_total: number | null;
  scholarship_total: number | null;
};

export type DomesticForm = { rows: DomesticRow[]; unit: string; note: string };

export async function getDomestic(): Promise<DomesticForm> {
  return (await axiosInstance.get<DomesticForm>("/ieqas/domestic")).data;
}

export async function putDomestic(
  rows: { semester: string; student_count: number; tuition_total: number; scholarship_total: number }[],
): Promise<DomesticForm> {
  return (await axiosInstance.put<DomesticForm>("/ieqas/domestic", rows)).data;
}

export type DeptFieldRow = { department: string; field_group: string };
export type DeptFieldMap = { rows: DeptFieldRow[]; unmapped: string[] };

export async function getDeptFieldMap(): Promise<DeptFieldMap> {
  return (await axiosInstance.get<DeptFieldMap>("/ieqas/dept-field-map")).data;
}

export async function putDeptFieldMap(rows: DeptFieldRow[]): Promise<DeptFieldMap> {
  return (await axiosInstance.put<DeptFieldMap>("/ieqas/dept-field-map", rows)).data;
}
