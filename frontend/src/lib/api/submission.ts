import { axiosInstance } from "@/lib/api/client";
import type { Track } from "@/lib/api/ieqas";
import { saveBlob } from "@/lib/api/tenant";

/**
 * 제출 파일 준비 (WO-31), for the 평가연도 on the screen.
 *
 *   getSubmission      → GET /ieqas/submission?track=…
 *   saveChecks         → PUT /ieqas/submission/{track}/checks
 *   downloadBlankForm  → GET /ieqas/submission/{track}/form
 *   downloadFilledForm → GET /ieqas/submission/{track}/filled
 *   downloadEvidenceZip → GET /ieqas/submission/{track}/evidence
 *   downloadProofZip   → GET /ieqas/submission/new/proofs
 *   downloadBestPracticeCover, downloadBestPracticeValues → GET /ieqas/submission/{track}/best-practice/…
 */

export type SubmissionChecks = { evidence: boolean; best_practice: boolean };

export type SubmissionState = {
  track: Track;
  year: number;
  /** file name of the 재단's blank workbook of the year; null while there is none */
  form: string | null;
  /** the same workbook with SettleOn's values; the warnings are what the staff still have to write in it */
  filled_form: string;
  form_notes: string[];
  form_warnings: string[];
  evidence_zip: string;
  /** 소명자 by indicator; missing = 증빙 없는 소명, as the 마감 점검 counts them */
  claims: { total: number; attached: number; missing: number; folders: string[] };
  /** 준비했음 of 별첨2, 제출함 of 우수사례 */
  checks: SubmissionChecks;
  /** the file names of what SettleOn makes for the 우수사례 보고서 */
  best_practice: { cover: string; values: string };
};

export async function getSubmission(track: Track): Promise<SubmissionState> {
  return (await axiosInstance.get<SubmissionState>("/ieqas/submission", { params: { track } })).data;
}

export async function saveChecks(track: Track, checks: Partial<SubmissionChecks>): Promise<SubmissionChecks> {
  return (await axiosInstance.put<SubmissionChecks>(`/ieqas/submission/${track}/checks`, { checks })).data;
}

async function download(path: string, name: string): Promise<void> {
  const res = await axiosInstance.get<Blob>(path, { responseType: "blob" });
  saveBlob(res.data, name);
}

export const downloadBlankForm = (s: SubmissionState) => download(`/ieqas/submission/${s.track}/form`, s.form ?? "");

export const downloadFilledForm = (s: SubmissionState) => download(`/ieqas/submission/${s.track}/filled`, s.filled_form);

export const downloadEvidenceZip = (s: SubmissionState) => download(`/ieqas/submission/${s.track}/evidence`, s.evidence_zip);

/** 별첨2 of 신규인증; `name` as the preview of 정성 실적 자료 shows it. */
export const downloadProofZip = (name: string) => download("/ieqas/submission/new/proofs", name);

/** 표지 of the 우수사례 보고서; `open`: 학교 실명 공개. */
export const downloadBestPracticeCover = (s: SubmissionState, open: boolean) =>
  download(`/ieqas/submission/${s.track}/best-practice/cover?name_open=${open}`, s.best_practice.cover);

export const downloadBestPracticeValues = (s: SubmissionState) =>
  download(`/ieqas/submission/${s.track}/best-practice/values`, s.best_practice.values);
