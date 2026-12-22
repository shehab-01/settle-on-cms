import { seeded, pick, ri, studentId, studentName, NATIONS } from "@/lib/seeded";
import { axiosInstance } from "@/lib/api/client";
import type { PillTone } from "@/components/common/pill";

const VISA_TYPES = ["D-2", "D-10", "E-7", "F-2"] as const;

export type VisaListRow = {
  id: string;
  name: string;
  nation: string;
  visa: string;
  expDate: string;
};

/** 비자유형별 명단 (샘플 60명, seed 7007). Kept for reference; not used now that
 *  getVisaList() is live. */
export function generateVisaList(): VisaListRow[] {
  const rng = seeded(7007);
  const rows: VisaListRow[] = [];
  for (let i = 0; i < 60; i++) {
    const id = studentId(rng, i);
    const name = studentName(rng);
    const nation = pick(rng, NATIONS);
    const visa = pick(rng, VISA_TYPES);
    const expDate =
      "2027." + String(ri(rng, 1, 12)).padStart(2, "0") + "." + String(ri(rng, 1, 28)).padStart(2, "0");
    rows.push({ id, name, nation, visa, expDate });
  }
  return rows;
}

export type VisaExpireRow = {
  id: string;
  name: string;
  visa: string;
  expDate: string;
  dday: number;
  tone: PillTone;
};

/** 만료임박 42명 = 90일14 + 60일23 + 30일5 (seed 8008). Kept for reference. */
export function generateVisaExpireList(): VisaExpireRow[] {
  const rng = seeded(8008);
  const rows: VisaExpireRow[] = [];
  for (let i = 0; i < 42; i++) {
    const id = studentId(rng, i);
    const name = studentName(rng);
    let dday: number, tone: PillTone;
    if (i < 14) {
      dday = ri(rng, 61, 90); tone = "amber";
    } else if (i < 37) {
      dday = ri(rng, 31, 60); tone = "orange";
    } else {
      dday = ri(rng, 1, 30); tone = "red";
    }
    const expDate = "2026.0" + ri(rng, 7, 9) + "." + String(ri(rng, 1, 28)).padStart(2, "0");
    rows.push({ id, name, visa: "D-2", expDate, dday, tone });
  }
  return rows;
}

/** Live: backend /visa/list already returns VisaListRow[]. */
export async function getVisaList(): Promise<VisaListRow[]> {
  return axiosInstance.get<VisaListRow[]>("/visa/list").then((r) => r.data);
}

/** Live: backend /visa/expire already returns VisaExpireRow[] (dday + tone). */
export async function getVisaExpireList(): Promise<VisaExpireRow[]> {
  return axiosInstance.get<VisaExpireRow[]>("/visa/expire").then((r) => r.data);
}

export type VisaSummary = {
  total: number;
  by_type: { type: string; count: number }[];
};

/** Live: visa-type distribution for the 비자 대시보드 + home chart. */
export async function getVisaSummary(): Promise<VisaSummary> {
  return axiosInstance.get<VisaSummary>("/visa/summary").then((r) => r.data);
}

/* ── 비자 변경 예정 (visa_change_requests) — live ── */

export type VisaChangeRow = {
  id: string; // request uuid
  sno: string;
  name: string;
  cur: string;
  next: string;
  date: string;
  status: { label: string; tone: PillTone };
  statusCode: string; // PREPARING | SUBMITTED | APPROVED | REJECTED
};

export const CHANGE_STATUS_OPTIONS = [
  { value: "PREPARING", label: "서류준비중" },
  { value: "SUBMITTED", label: "접수완료" },
  { value: "APPROVED", label: "승인완료" },
  { value: "REJECTED", label: "반려" },
];

export async function getVisaChanges(): Promise<VisaChangeRow[]> {
  return axiosInstance.get<VisaChangeRow[]>("/visa/changes").then((r) => r.data);
}

export async function createVisaChange(body: {
  student_no: string;
  to_visa: string;
  from_visa?: string;
  planned_date?: string; // "YYYY-MM-DD"
  status?: string;
}): Promise<VisaChangeRow> {
  return axiosInstance.post<VisaChangeRow>("/visa/changes", body).then((r) => r.data);
}

export async function updateVisaChange(
  id: string,
  body: { status?: string; to_visa?: string; from_visa?: string; planned_date?: string },
): Promise<VisaChangeRow> {
  return axiosInstance.patch<VisaChangeRow>(`/visa/changes/${id}`, body).then((r) => r.data);
}

export async function deleteVisaChange(id: string): Promise<void> {
  await axiosInstance.delete(`/visa/changes/${id}`);
}

/** Live: 전환 흐름 chart — change requests grouped by from→to. */
export async function getVisaFlow(): Promise<{ label: string; value: number }[]> {
  return axiosInstance.get<{ label: string; value: number }[]>("/visa/flow").then((r) => r.data);
}

/* ── 체류연장 신청현황 (visa_records.extension_*) — live ── */

export type VisaExtensionRow = {
  id: string; // student_no
  name: string;
  visa: string;
  expDate: string;
  applyDate: string;
  status: { label: string; tone: PillTone };
  statusCode: string; // "" | APPLIED | REVIEWING | APPROVED | REJECTED
};

export type VisaExtensionSummary = {
  applied: number;
  reviewing: number;
  notApplied: number; // 미신청, 90일 이내 만료 (not yet expired)
  expired: number; // 미신청, 체류기간 경과
  rows: VisaExtensionRow[];
};

export const EXT_STATUS_OPTIONS = [
  { value: "NONE", label: "미신청" },
  { value: "APPLIED", label: "신청완료" },
  { value: "REVIEWING", label: "심사중" },
  { value: "APPROVED", label: "승인완료" },
  { value: "REJECTED", label: "반려" },
];

export async function getVisaExtension(): Promise<VisaExtensionSummary> {
  return axiosInstance.get<VisaExtensionSummary>("/visa/extension").then((r) => r.data);
}

/* ── 출입국 방문예약 현황 (visa_records.appointment_*) — live ── */

export type VisaAppointmentRow = {
  id: string; // student_no
  name: string;
  reason: string;
  datetime: string;
  org: string;
  status: { label: string; tone: PillTone };
  booked: boolean;
};

export async function getVisaAppointments(): Promise<VisaAppointmentRow[]> {
  return axiosInstance.get<VisaAppointmentRow[]>("/visa/appointments").then((r) => r.data);
}

/** Per-student 연장·예약 workflow fields (visa_records must already exist). */
export async function patchVisaWorkflow(
  studentNo: string,
  body: {
    extension_status?: string | null;
    extension_apply_date?: string | null;
    appointment_at?: string | null;
    appointment_reason?: string | null;
    appointment_org?: string | null;
  },
): Promise<void> {
  await axiosInstance.patch(`/visa/student/${studentNo}`, body);
}
