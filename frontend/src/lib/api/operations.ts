import { axiosInstance } from "@/lib/api/client";
import type { PillTone } from "@/components/common/pill";

/**
 * Operations center — 상담 이력 + 감사로그 + 민원 이력. All live (real DB).
 *
 * audit_logs is populated at runtime by uploads/recalc; counseling_records +
 * complaints are demo-seeded. No USE_MOCK branch — always hits backend.
 */

export type CounselRow = {
  id: string;
  date: string;
  student_no: string;
  name: string;
  type: string;
  counselor: string;
  memo: string;
};

export type AuditRow = {
  id: string;
  datetime: string;
  actor: string;
  action: string;
  /** the stored action, e.g. IEQAS_CLAIMS_UPDATE */
  code: string;
  target: string;
  /** WO-14: 변경 전·후 값 (null when the entry has none) */
  before: unknown;
  after: unknown;
};

export async function getCounsel(): Promise<CounselRow[]> {
  return axiosInstance.get<CounselRow[]>("/operations/counsel").then((r) => r.data);
}

export type CounselCreate = {
  student_no: string;
  counsel_date?: string; // YYYY-MM-DD; omit → 오늘
  counsel_type?: string;
  memo?: string;
  counselor?: string;
};

export async function createCounsel(body: CounselCreate): Promise<CounselRow> {
  return axiosInstance
    .post<CounselRow>("/operations/counsel", body)
    .then((r) => r.data);
}

export async function getAuditLog(): Promise<AuditRow[]> {
  return axiosInstance.get<AuditRow[]>("/operations/audit").then((r) => r.data);
}

// ── 민원 이력 ──────────────────────────────────────────────────────────────
export type ComplaintStatus = "RECEIVED" | "IN_PROGRESS" | "RESOLVED";

export type ComplaintRow = {
  id: string;
  date: string;
  student_no: string;
  type: string;
  status: ComplaintStatus;
  status_label: string;
  tone: PillTone;
};

export async function getComplaints(): Promise<ComplaintRow[]> {
  return axiosInstance.get<ComplaintRow[]>("/operations/complaints").then((r) => r.data);
}

export async function createComplaint(body: {
  complaint_type: string;
  student_no?: string;
  content?: string;
  status?: ComplaintStatus;
  received_date?: string;
}): Promise<ComplaintRow> {
  return axiosInstance
    .post<ComplaintRow>("/operations/complaints", body)
    .then((r) => r.data);
}

export const COMPLAINT_STATUS_OPTIONS: { value: ComplaintStatus; label: string }[] = [
  { value: "RECEIVED", label: "접수" },
  { value: "IN_PROGRESS", label: "처리중" },
  { value: "RESOLVED", label: "처리완료" },
];
