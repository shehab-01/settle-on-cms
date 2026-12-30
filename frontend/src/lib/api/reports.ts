import { axiosInstance } from "@/lib/api/client";
import type { Track } from "@/lib/api/ieqas";
import { saveBlob, type YearCheckItem } from "@/lib/api/tenant";

/**
 * 정량지표 보고서 .hwpx (WO-21, 28, 29), for the 평가연도 on the screen.
 *
 *   getReports     → GET  /ieqas/reports?track=…
 *   makeReport     → POST /ieqas/reports
 *   downloadReport → GET  /ieqas/reports/{id}/file
 */

export type ReportFile = {
  id: string;
  file_name: string;
  draft: boolean;
  /** 초안(정성 미완): made for 신규인증 before the six 정성 지표 were done */
  unfinished: boolean;
  with_cover: boolean;
  /** 평가연도 of the rules it was made with */
  rule_year: number;
  created_at: string;
  created_by: string | null;
  /** 제출용: made with the values the year is closed with */
  submission: boolean;
};

export type ReportState = {
  year: number;
  draft: boolean;
  closed: boolean;
  /** what has to be 0 before a report can be made; always empty for a 초안 */
  blocks: Omit<YearCheckItem, "level">[];
  /** the texts of the report that are typed on another screen */
  inputs: { video30_rule?: string };
  files: ReportFile[];
};

export async function getReports(track: Track): Promise<ReportState> {
  return (await axiosInstance.get<ReportState>("/ieqas/reports", { params: { track } })).data;
}

export async function makeReport(track: Track, withCover: boolean): Promise<ReportFile> {
  return (await axiosInstance.post<ReportFile>("/ieqas/reports", { track, with_cover: withCover })).data;
}

export async function downloadReport(f: ReportFile): Promise<void> {
  const res = await axiosInstance.get<Blob>(`/ieqas/reports/${f.id}/file`, { responseType: "blob" });
  saveBlob(res.data, f.file_name);
}
