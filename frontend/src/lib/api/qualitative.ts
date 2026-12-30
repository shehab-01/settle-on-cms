import type { JSONContent } from "@tiptap/core";
import type { AxiosRequestConfig } from "axios";

import { axiosInstance } from "@/lib/api/client";
import { saveBlob } from "@/lib/api/tenant";
import type { QualForm, VideoRule } from "@/lib/qual-tables";

/** 정성 실적 자료 (WO-33, backend /ieqas/qualitative), for the 평가연도 on the screen; the same for every track. */

export type QualState = "none" | "writing" | "done" | "na";

export type QualIndicator = {
  /** 서식1's number ("1-1"); `no` is how it is written ("Ⅰ-1"), `sub` its row of 종합 판정 ("A-1") */
  code: string;
  no: string;
  sub: string;
  name: string;
  state: QualState;
  /** 해당사항 없음 without its 사유 */
  needs_reason: boolean;
};

export type QualOverview = {
  year: number;
  school: string;
  indicators: QualIndicator[];
  /** 완료 and 해당없음 */
  settled: number;
  total: number;
  /** 별첨2, as its zip will be */
  proofs: {
    zip: string;
    count: number;
    missing_pages: string[];
    folders: { name: string; files: { name: string; page: number | null }[] }[];
  };
};

export type QualFile = {
  id: string;
  file_name: string;
  size_bytes: number;
  is_proof: boolean;
  report_page: number | null;
  ai_allowed: boolean;
  created_at: string;
};

export type QualText = {
  doc: JSONContent;
  not_applicable: boolean;
  na_reason: string;
  /** 별첨1 표 입력: Ⅰ-1, Ⅱ-2 and Ⅱ-3 of a school of the 신규 track, else null; `rule`: Ⅱ-2 only */
  form: QualForm | null;
  rule: VideoRule | null;
  done: boolean;
  /** what the next save has to name: somebody else may have saved in between */
  version: number;
  state: QualState;
  updated_at: string | null;
  updated_by: string | null;
};

export type QualDetail = QualText & {
  code: string;
  no: string;
  sub: string;
  name: string;
  /** 서식1's own headings and 작성방법 */
  sections: { title: string; note: string | null; tables: string[]; how: string[] }[];
  files: QualFile[];
  /** the year before, when it has a text to take over */
  last_year: number | null;
};

/** A `rule` that is null is left as it is: it is sent only when it was changed here. */
export type QualDraft = Pick<QualText, "doc" | "not_applicable" | "na_reason" | "form" | "rule">;

const ROOT = "/ieqas/qualitative";
const multipart: AxiosRequestConfig = { headers: { "Content-Type": undefined } as unknown as Record<string, string> };

export async function getQualitative(): Promise<QualOverview> {
  return (await axiosInstance.get<QualOverview>(ROOT)).data;
}

export async function getQualText(code: string): Promise<QualDetail> {
  return (await axiosInstance.get<QualDetail>(`${ROOT}/${code}`)).data;
}

export async function putQualText(code: string, version: number, draft: QualDraft): Promise<QualText> {
  return (await axiosInstance.put<QualText>(`${ROOT}/${code}`, { version, ...draft })).data;
}

export async function putQualDone(code: string, version: number, done: boolean): Promise<QualText> {
  return (await axiosInstance.put<QualText>(`${ROOT}/${code}/done`, { version, done })).data;
}

export async function copyLastYear(code: string, version: number): Promise<QualText> {
  return (await axiosInstance.post<QualText>(`${ROOT}/${code}/copy-last-year`, { version })).data;
}

export async function uploadQualImage(blob: Blob, name: string): Promise<string> {
  const fd = new FormData();
  fd.append("file", blob, name);
  return (await axiosInstance.post<{ id: string }>(`${ROOT}/images`, fd, multipart)).data.id;
}

export function qualImageUrl(id: string): string {
  return `${axiosInstance.defaults.baseURL}${ROOT}/images/${id}`;
}

export async function uploadQualFile(code: string, file: File): Promise<QualFile> {
  const fd = new FormData();
  fd.append("file", file);
  return (await axiosInstance.post<QualFile>(`${ROOT}/${code}/files`, fd, multipart)).data;
}

export async function patchQualFile(
  id: string,
  changes: { is_proof?: boolean; report_page?: number | null; ai_allowed?: boolean; no_personal_data?: boolean },
): Promise<QualFile> {
  return (await axiosInstance.patch<QualFile>(`${ROOT}/files/${id}`, changes)).data;
}

export async function deleteQualFile(id: string): Promise<void> {
  await axiosInstance.delete(`${ROOT}/files/${id}`);
}

export async function downloadQualFile(f: QualFile): Promise<void> {
  const res = await axiosInstance.get<Blob>(`${ROOT}/files/${f.id}`, { responseType: "blob" });
  saveBlob(res.data, f.file_name);
}

export const QUAL_ACCEPT = ".pdf,.jpg,.jpeg,.png,.gif,.hwp,.hwpx,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.zip";
export const QUAL_FILE_MB = 20;
