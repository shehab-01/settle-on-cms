import { USE_MOCK, mock, axiosInstance } from "@/lib/api/client";
import { NOTIFICATIONS } from "@/data/notifications";
import type { Notification } from "@/types/student";

export async function getNotifications(): Promise<Notification[]> {
  if (USE_MOCK) return mock(NOTIFICATIONS);
  return axiosInstance.get<Notification[]>("/notifications").then((r) => r.data);
}
