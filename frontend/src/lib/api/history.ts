import { axiosInstance } from "@/lib/api/client";
import type { PillTone } from "@/components/common/pill";

/** Certification-history logs — 보완요청 + 조치내역. Live (demo-seeded). */

export type RequestStatus = "PENDING" | "IN_PROGRESS" | "DONE";

export type RequestRow = {
  id: string;
  date: string;
  content: string;
  indicator: string;
  deadline: string;
  status: RequestStatus;
  status_label: string;
  tone: PillTone;
};

export async function getRequests(): Promise<RequestRow[]> {
  return axiosInstance.get<RequestRow[]>("/history/requests").then((r) => r.data);
}

export async function createRequest(body: {
  content: string;
  indicator?: string;
  deadline?: string;
  received_date?: string;
  status?: RequestStatus;
}): Promise<RequestRow> {
  return axiosInstance.post<RequestRow>("/history/requests", body).then((r) => r.data);
}

export const REQUEST_STATUS_OPTIONS: { value: RequestStatus; label: string }[] = [
  { value: "PENDING", label: "대기" },
  { value: "IN_PROGRESS", label: "처리 중" },
  { value: "DONE", label: "처리 완료" },
];

export type ActionKind = "SUBMISSION" | "ALERT" | "INFO";

export type ActionRow = {
  id: string;
  title: string;
  meta: string;
  color: string;
};

export async function getActions(): Promise<ActionRow[]> {
  return axiosInstance.get<ActionRow[]>("/history/actions").then((r) => r.data);
}

export async function createAction(body: {
  title: string;
  actor?: string;
  action_date?: string;
  kind?: ActionKind;
}): Promise<ActionRow> {
  return axiosInstance.post<ActionRow>("/history/actions", body).then((r) => r.data);
}

export const ACTION_KIND_OPTIONS: { value: ActionKind; label: string }[] = [
  { value: "SUBMISSION", label: "제출/완료" },
  { value: "ALERT", label: "알림/경고" },
  { value: "INFO", label: "일반/안내" },
];
