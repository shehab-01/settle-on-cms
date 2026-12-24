import { axiosInstance } from "@/lib/api/client";
import { clearChosenYear } from "@/lib/eval-year";
import type { UserRole, UserStatus } from "@/types/user";

/** The signed-in user, from GET /auth/me (also returned by login / set-password). */
export type Me = {
  id: string;
  name: string | null;
  email: string;
  role: UserRole;
  status: UserStatus;
  tenant_id: string | null;
  tenant_name: string | null;
  /** URL slug (tenants.slug, e.g. "gangseo"). Display/UX only — not the security boundary. */
  tenant_slug: string | null;
};

/** What an emailed link is for, from GET /auth/password/token. */
export type LinkInfo = {
  purpose: "invite" | "reset";
  email: string;
  name: string | null;
  tenant_name: string | null;
};

export async function getMe(): Promise<Me> {
  return axiosInstance.get<Me>("/auth/me").then((r) => r.data);
}

export async function login(email: string, password: string): Promise<Me> {
  clearChosenYear(); // the last user's choice; a new session starts on the current year
  return axiosInstance.post<Me>("/auth/login", { email, password }).then((r) => r.data);
}

export async function logout(): Promise<void> {
  await axiosInstance.post("/auth/logout");
  clearChosenYear();
}

/** Always resolves the same way whether or not the email has an account. */
export async function requestPasswordReset(email: string): Promise<void> {
  await axiosInstance.post("/auth/password/forgot", { email });
}

export async function getLinkInfo(token: string): Promise<LinkInfo> {
  return axiosInstance
    .get<LinkInfo>("/auth/password/token", { params: { token } })
    .then((r) => r.data);
}

/** Complete an invite or reset; signs the user in. */
export async function setPasswordWithToken(body: {
  token: string;
  password: string;
  name?: string;
}): Promise<Me> {
  return axiosInstance.post<Me>("/auth/password/set", body).then((r) => r.data);
}

export async function changePassword(
  currentPassword: string,
  newPassword: string,
): Promise<void> {
  await axiosInstance.post("/auth/password/change", {
    current_password: currentPassword,
    new_password: newPassword,
  });
}

/** Where to land after signing in: operators → /admin, everyone else → their tenant dashboard. */
export function homeFor(me: Me): string {
  if (me.role === "super_admin") return "/admin";
  return me.tenant_slug ? `/${me.tenant_slug}/dashboard` : "/dashboard";
}

/** Only allow same-site relative redirects from ?next= (no //evil.com). */
export function safeNext(next: string | null | undefined): string | null {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
    return null;
  }
  return next;
}
