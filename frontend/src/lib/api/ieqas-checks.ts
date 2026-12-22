import type { AxiosRequestConfig } from "axios";

import { axiosInstance } from "@/lib/api/client";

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
