import axios, { AxiosError, AxiosResponse } from "axios";

import { chosenYear, YEAR_HEADER } from "@/lib/eval-year";

/**
 * Canonical axios instance.
 *
 * withCredentials so the httpOnly `cms_session` cookie rides along (dev:
 * frontend :2020 ↔ backend :3030 are same-site; prod: same-origin via /api).
 * A 401 on a normal API call means the session ended (expired, password
 * changed, account deactivated) → go to /login and come back afterwards.
 */
export const axiosInstance = axios.create({
  // Prod image: "/api" (same-origin through Caddy). Dev: http://localhost:3030.
  baseURL: process.env.NEXT_PUBLIC_API_URL || "/api",
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
});

/** Pages reachable without a session — never bounce from these. */
const PUBLIC_PATHS = ["/login", "/forgot-password", "/invite", "/reset-password"];

function onPublicPage(): boolean {
  const path = window.location.pathname;
  return PUBLIC_PATHS.some((p) => path === p || path.startsWith(`${p}/`));
}

// The 평가연도 chosen on the screen; /tenant/years and /auth describe the school and the user, not a year.
axiosInstance.interceptors.request.use((request) => {
  const year = chosenYear();
  const url = request.url ?? "";
  if (year !== null && !url.startsWith("/tenant/years") && !url.startsWith("/auth/")) {
    request.headers.set(YEAR_HEADER, String(year));
  }
  return request;
});

axiosInstance.interceptors.response.use(
  (response: AxiosResponse) => response,
  async (error: AxiosError<{ detail?: string; message?: string }>) => {
    const status = error.response?.status;
    const url = error.config?.url ?? "";

    // /auth/* calls (login with a wrong password, an expired link, …) report
    // their 401s to the form that made them instead of redirecting.
    if (
      status === 401 &&
      typeof window !== "undefined" &&
      !url.startsWith("/auth/") &&
      !onPublicPage()
    ) {
      const next = window.location.pathname + window.location.search;
      window.location.href = `/login?next=${encodeURIComponent(next)}`;
    }

    const detail = error.response?.data?.detail;
    const serverMessage =
      (typeof detail === "string" ? detail : undefined) ??
      error.response?.data?.message ??
      error.message ??
      "An unexpected error occurred.";

    if (process.env.NODE_ENV === "development") {
      console.error(`[API Error] ${status ?? "Network"}: ${serverMessage}`);
    }

    const err = new Error(serverMessage) as Error & { status?: number };
    err.status = status;
    return Promise.reject(err);
  },
);

export default axiosInstance;
