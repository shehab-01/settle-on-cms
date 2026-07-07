import axios, {
  AxiosError,
  AxiosResponse,
  InternalAxiosRequestConfig,
} from "axios";

/**
 * Canonical axios instance.
 *
 * withCredentials so the httpOnly session cookies ride along cross-origin
 * (frontend :2020 ↔ backend :3030, same-site). On a 401 we transparently try
 * one token refresh and replay the request; if refresh fails we bounce to /login.
 */
export const axiosInstance = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL, // http://localhost:3030
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
});

axiosInstance.interceptors.request.use(
  (config) => config,
  (error: AxiosError) => Promise.reject(error),
);

// ─── refresh-on-401 (single-flight) ────────────────────────────────────────
let isRefreshing = false;
let waiters: Array<(ok: boolean) => void> = [];

/** Endpoints that must NOT trigger a refresh attempt (avoids loops). */
function noRetry(url?: string): boolean {
  if (!url) return false;
  return (
    url.includes("/auth/refresh") ||
    url.includes("/auth/logout") ||
    url.includes("/auth/google")
  );
}

axiosInstance.interceptors.response.use(
  (response: AxiosResponse) => response,
  async (error: AxiosError<{ detail?: string; message?: string }>) => {
    const original = error.config as
      | (InternalAxiosRequestConfig & { _retry?: boolean })
      | undefined;
    const status = error.response?.status;

    if (status === 401 && original && !original._retry && !noRetry(original.url)) {
      original._retry = true;

      if (isRefreshing) {
        // Queue behind the in-flight refresh, then replay.
        return new Promise((resolve, reject) => {
          waiters.push((ok) =>
            ok ? resolve(axiosInstance(original)) : reject(error),
          );
        });
      }

      isRefreshing = true;
      try {
        await axiosInstance.post("/auth/refresh");
        waiters.forEach((w) => w(true));
        waiters = [];
        return axiosInstance(original);
      } catch (refreshErr) {
        waiters.forEach((w) => w(false));
        waiters = [];
        if (
          typeof window !== "undefined" &&
          !window.location.pathname.startsWith("/login")
        ) {
          window.location.href = "/login";
        }
        return Promise.reject(refreshErr);
      } finally {
        isRefreshing = false;
      }
    }

    const serverMessage =
      error.response?.data?.detail ??
      error.response?.data?.message ??
      error.message ??
      "An unexpected error occurred.";

    if (process.env.NODE_ENV === "development") {
      console.error(`[API Error] ${status ?? "Network"}: ${serverMessage}`);
    }

    return Promise.reject(new Error(serverMessage));
  },
);

export default axiosInstance;
