import { axiosInstance } from "@/lib/api/client";
import type { PillTone } from "@/components/common/pill";

/**
 * Evidence (증빙자료 관리대장, official sheet 15) — live. Feeds Operations 증빙자료
 * and History 제출자료.
 */

export type EvidenceStatus = "MISSING" | "DRAFTING" | "REVIEWED" | "SUBMITTED";

export type EvidenceRow = {
  id: string;
  indicator: string;
  title: string;
  related_sheet: string | null;
  status: EvidenceStatus;
  status_label: string;
  tone: PillTone;
  manager: string;
  version: string;
  last_modified: string;
};

export type EvidenceSummary = {
  total: number;
  missing: number;
  drafting: number;
  reviewed: number;
  submitted: number;
};

export type EvidenceListResult = { items: EvidenceRow[]; summary: EvidenceSummary };

export async function getEvidence(): Promise<EvidenceListResult> {
  return axiosInstance.get<EvidenceListResult>("/evidence").then((r) => r.data);
}

export async function updateEvidence(
  id: string,
  body: { status?: EvidenceStatus; manager?: string },
): Promise<EvidenceRow> {
  return axiosInstance.patch<EvidenceRow>(`/evidence/${id}`, body).then((r) => r.data);
}

export const EVIDENCE_STATUS_OPTIONS: { value: EvidenceStatus; label: string }[] = [
  { value: "MISSING", label: "미작성" },
  { value: "DRAFTING", label: "작성중" },
  { value: "REVIEWED", label: "검토완료" },
  { value: "SUBMITTED", label: "제출완료" },
];
