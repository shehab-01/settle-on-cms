import { axiosInstance } from "@/lib/api/client";
import type {
  InviteOutcome,
  ManagedUser,
  UserDetail,
  UserRole,
  UserStatus,
} from "@/types/user";

/**
 * 사용자 관리 — live, tenant-scoped. The list only ever contains the current
 * university's users (대학 관리자 + 국제처 담당자); the SaaS operator lives in the
 * /admin console. Writes require a 대학 관리자 (backend enforces it).
 * No USE_MOCK branch — always hits the backend.
 */

export async function getUsers(): Promise<ManagedUser[]> {
  return axiosInstance.get<ManagedUser[]>("/users").then((r) => r.data);
}

/** Invite a user into the current tenant: creates the account and emails a set-password link. */
export async function inviteUser(body: {
  email: string;
  name?: string;
  role?: Exclude<UserRole, "super_admin">;
}): Promise<ManagedUser & { invite: InviteOutcome }> {
  return axiosInstance.post("/users", body).then((r) => r.data);
}

/** Re-send the invite (new link; the old one stops working). */
export async function resendInvite(id: string): Promise<InviteOutcome> {
  return axiosInstance.post<InviteOutcome>(`/users/${id}/invite`).then((r) => r.data);
}

/** Delete an invited account that never accepted (e.g. a mistyped email). */
export async function cancelInvite(id: string): Promise<void> {
  await axiosInstance.delete(`/users/${id}`);
}

export async function getUser(id: string): Promise<UserDetail | null> {
  return axiosInstance
    .get<UserDetail>(`/users/${id}`)
    .then((r) => r.data)
    .catch(() => null);
}

export async function setUserRole(
  id: string,
  role: UserRole,
): Promise<{ id: string; role: UserRole }> {
  return axiosInstance.patch(`/users/${id}/role`, { role }).then((r) => r.data);
}

export async function setUserStatus(
  id: string,
  status: Exclude<UserStatus, "invited">,
): Promise<{ id: string; status: UserStatus }> {
  return axiosInstance.patch(`/users/${id}/status`, { status }).then((r) => r.data);
}
