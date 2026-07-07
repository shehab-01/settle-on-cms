import { axiosInstance } from "@/lib/api/client";
import type { Notification } from "@/types/student";

/** LIVE — actionable alerts derived from visa expiry + risk engine + indicators. */
export async function getNotifications(): Promise<Notification[]> {
  return axiosInstance
    .get<Notification[]>("/notifications")
    .then((r) => r.data)
    .catch(() => []);
}
