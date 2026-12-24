import type { AxiosRequestConfig } from "axios";

import { axiosInstance } from "@/lib/api/client";
import type { Stage } from "@/lib/api/ieqas";

/**
 * 소명 입력 (WO-08, backend /ieqas/claims, /ieqas/evidence). 언어·중도탈락 are code claims (one code per 학번);
 * 등록금·법령교육 are a 소명 on the form (6)·(7) rows (학번 + 학기 / 프로그램ID) with a 사유 and a 메모. A 법령교육 소명 of a
 * student without a form (7) row has the key NO_ROW.
 */

export const NO_ROW = "@none";
/** 기타: the memo is required */
export const REASON_OTHER = 4;

export type ClaimIndicator = "lang_new" | "lang_enrolled" | "dropout" | "tuition" | "law_edu";

export type ClaimTab = {
  indicator: ClaimIndicator;
  label: string;
  kind: "code" | "row";
  total: number;
  counted: number;
  no_evidence: number;
  pending: number;
};

export type EvidenceFile = {
  id: string;
  file_name: string;
  size_bytes: number;
  content_type: string;
  created_at: string | null;
};

export type ClaimRow = {
  student_no: string;
  name: string | null;
  in_roster: boolean;
  department?: string;
  nationality?: string;
  admission_term?: string | null;
  enrollment_status?: string | null;
  evidence: EvidenceFile[];
  notes?: string[];
  claim_status?: string | null;
  counted?: boolean;
  /** 증빙 필요: the 소명 유형 needs 증빙 and has none; it counts all the same (WO-R1) */
  needs_evidence?: boolean;
  // code claims
  code?: number | null;
  other_reason?: string | null;
  term?: string | null;
  source?: "upload" | "manual" | null;
  evidence_ref?: string | null;
  /** 언어 ③: the 사전평가 점수, this student's minimum, and 기준 미달 (shown only, WO-R4) */
  pretest_score?: string | null;
  pretest_min?: string | null;
  pretest_below?: boolean;
  /** 언어 신입 ⑤: 어학연수 수료일, and the period in which it is accepted for this student */
  completed_on?: string | null;
  completion_from?: string | null;
  completion_to?: string | null;
  outside?: boolean;
  column?: string;
  met_by?: string | null;
  candidate?: boolean;
  dropped_in_window?: boolean;
  // row claims
  row_no?: number;
  key?: string;
  semester?: string;
  program_id?: string;
  completed?: boolean;
  claimed?: boolean;
  included_before?: boolean;
  has_row?: boolean;
  reason?: number | null;
  memo?: string | null;
  /** 연번 in the indicator's 명단; empty when the row is not listed there */
  seq?: number | null;
};

export type ClaimScreen = {
  indicator: ClaimIndicator;
  label: string;
  editable: boolean;
  kind: "code" | "row";
  codes: { code: number; label: string }[];
  reasons: { code: number; label: string }[];
  /** 언어: the accepted English scores as the rules hold them; [] otherwise (WO-V6) */
  english_scores: { test: string; minimum: string; period: string }[];
  /** 언어: the 소명 code that takes a 사전평가 점수 (WO-R4) */
  pretest_code: number | null;
  /** 언어 신입: the 소명 code that takes an 어학연수 수료일 */
  completion_code: number | null;
  /** short rules of this 평가연도 to show with the 소명 유형 (SKA, 증빙 형식) */
  notices: string[];
  /** "대상 아님": 소명 of students or rows that went away when an upload was undone (kept, not counted) */
  hidden: { student_no: string; place: string | null; text: string; memo: string | null }[];
  before: Stage;
  after: Stage;
  summary: { total: number; counted: number; no_evidence?: number; pending?: number } | null;
  rows: ClaimRow[];
  preview: boolean;
  ieqas?: { ok: boolean; label?: string; error?: string };
};

export type ClaimEdit = { student_no: string; code: number; other_reason?: string | null; term?: string | null; pretest_score?: string | null; completed_on?: string | null };
export type RowClaim = { student_no: string; key: string; reason?: number | null; memo?: string | null };
export type ClaimsBody = { claims?: ClaimEdit[]; rows?: RowClaim[] };

const multipart: AxiosRequestConfig = { headers: { "Content-Type": undefined } as unknown as Record<string, string> };

export async function getClaimTabs(): Promise<ClaimTab[]> {
  return (await axiosInstance.get<ClaimTab[]>("/ieqas/claims")).data;
}

export async function getClaims(indicator: ClaimIndicator): Promise<ClaimScreen> {
  return (await axiosInstance.get<ClaimScreen>(`/ieqas/claims/${indicator}`)).data;
}

/** Replace the indicator's 소명 set; with ``dryRun`` the values come back without saving. */
export async function putClaims(indicator: ClaimIndicator, body: ClaimsBody, dryRun = false): Promise<ClaimScreen> {
  const res = await axiosInstance.put<ClaimScreen>(`/ieqas/claims/${indicator}`, body, {
    params: dryRun ? { dry_run: true } : undefined,
  });
  return res.data;
}

export async function uploadEvidence(indicator: ClaimIndicator, studentNo: string, file: File): Promise<EvidenceFile> {
  const fd = new FormData();
  fd.append("indicator", indicator);
  fd.append("student_no", studentNo);
  fd.append("file", file);
  return (await axiosInstance.post<EvidenceFile>("/ieqas/evidence", fd, multipart)).data;
}

export async function deleteEvidence(id: string): Promise<void> {
  await axiosInstance.delete(`/ieqas/evidence/${id}`);
}

export async function downloadEvidence(f: EvidenceFile): Promise<void> {
  const res = await axiosInstance.get<Blob>(`/ieqas/evidence/${f.id}`, { responseType: "blob" });
  const url = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = url;
  a.download = f.file_name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const EVIDENCE_ACCEPT = ".pdf,.jpg,.jpeg,.png,.gif,.hwp,.hwpx,.doc,.docx,.xls,.xlsx,.zip";
