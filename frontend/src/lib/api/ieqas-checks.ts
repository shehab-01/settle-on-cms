import type { AxiosRequestConfig } from "axios";

import { axiosInstance } from "@/lib/api/client";
import { draftMarked } from "@/stores/year-store";

/**
 * 서식 검증 (WO-10, X-05, backend POST /ieqas/form-check): the school's own filled 02 workbook against SettleOn,
 * cell by cell. The file is not stored; `save_review` also stores the workbook's 대학 검토 값.
 */

export type CellCheckKind = "input" | "review" | "auto" | "check";
export type CellCheckStatus = "match" | "diff" | "missing" | "unknown";

export type CellCheck = {
  indicator: string;
  indicator_label: string;
  stage: "before" | "after" | "input";
  kind: CellCheckKind;
  label: string;
  /** "시트명!F11" */
  cell: string;
  settleon: string | null;
  school: string | null;
  status: CellCheckStatus;
  note: string;
};

export type ReviewError = { cell: string; indicator: string; stage: string; value: string | null; message: string };

export type FormCheck = {
  file_name: string;
  track: "new" | "monitoring" | "survey";
  track_label: string;
  eval_year: number;
  passed: boolean;
  counts: Record<CellCheckStatus, number>;
  warnings: string[];
  kinds: Record<CellCheckKind, string>;
  stages: Record<CellCheck["stage"], string>;
  rows: CellCheck[];
  /** only with save_review */
  saved_reviews?: number;
  review_errors?: ReviewError[];
};

/** Let the browser set multipart/form-data with its boundary (the instance defaults to JSON). */
function multipartConfig(): AxiosRequestConfig {
  return { headers: { "Content-Type": undefined } as unknown as Record<string, string> };
}

export async function checkForm(file: File, saveReview = false): Promise<FormCheck> {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("save_review", saveReview ? "true" : "false");
  return (await axiosInstance.post<FormCheck>("/ieqas/form-check", fd, multipartConfig())).data;
}

/**
 * 서식 자동값 대조 (WO-16, backend POST /ieqas/template-check): SettleOn fills each track's blank 02 template with
 * the school's data, LibreOffice recalculates it, and every 재단 양식 값 is compared with SettleOn's.
 */

export type AutoCheckStatus = "match" | "diff" | "no_input";

export type AutoCheck = {
  indicator: string;
  indicator_label: string;
  stage: "before" | "after";
  /** "시트명!F11" */
  cell: string;
  settleon: string | null;
  workbook: string | null;
  status: AutoCheckStatus;
  note: string;
};

export type TemplateCheckTrack = {
  track: "new" | "monitoring" | "survey";
  track_label: string;
  /** the school's own track (the others are previews) */
  own: boolean;
  counts: Record<AutoCheckStatus, number>;
  passed: boolean;
  warnings: string[];
  rows: AutoCheck[];
};

export type TemplateCheck = {
  eval_year: number;
  own_track: string;
  tracks: TemplateCheckTrack[];
  diff: number;
  passed: boolean;
};

export async function runTemplateCheck(): Promise<TemplateCheck> {
  return (await axiosInstance.post<TemplateCheck>("/ieqas/template-check", {})).data;
}

/** The three recalculated 02 workbooks, filled with SettleOn's data (zip). */
export async function downloadFilledForms(evalYear: number): Promise<void> {
  const res = await axiosInstance.post<Blob>("/ieqas/template-check?download=true", {}, { responseType: "blob" });
  const url = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = url;
  a.download = draftMarked(`SettleOn_02_${evalYear}.zip`);
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
