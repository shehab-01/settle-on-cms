import { axiosInstance } from "@/lib/api/client";
import { saveBlob, type YearCheckItem } from "@/lib/api/tenant";

/**
 * 정량지표 보고서 .hwpx (WO-21, 28, 29), for the 평가연도 on the screen; 모니터링 and 실태조사 only.
 *
 *   getReports       → GET  /ieqas/reports?track=…
 *   makeReport       → POST /ieqas/reports
 *   downloadReport   → GET  /ieqas/reports/{id}/file
 *   saveReportInputs → PUT  /ieqas/report-inputs/{track}
 */

export type ReportTrack = "monitoring" | "survey";

export type ReportFile = {
  id: string;
  file_name: string;
  draft: boolean;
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
  /** the cells the staff write themselves */
  inputs: { video30_rule?: string };
  files: ReportFile[];
};

export async function getReports(track: ReportTrack): Promise<ReportState> {
  return (await axiosInstance.get<ReportState>("/ieqas/reports", { params: { track } })).data;
}

export async function makeReport(track: ReportTrack, withCover: boolean): Promise<ReportFile> {
  return (await axiosInstance.post<ReportFile>("/ieqas/reports", { track, with_cover: withCover })).data;
}

export async function downloadReport(f: ReportFile): Promise<void> {
  const res = await axiosInstance.get<Blob>(`/ieqas/reports/${f.id}/file`, { responseType: "blob" });
  saveBlob(res.data, f.file_name);
}

export async function saveReportInputs(track: ReportTrack, values: ReportState["inputs"]): Promise<ReportState["inputs"]> {
  return (await axiosInstance.put<ReportState["inputs"]>(`/ieqas/report-inputs/${track}`, { values })).data;
}
