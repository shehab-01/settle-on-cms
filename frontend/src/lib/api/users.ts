import { axiosInstance } from "@/lib/api/client";
import type { ManagedUser, UserDetail, UserRole, UserStatus } from "@/types/user";

/**
 * 사용자 관리 — live, tenant-scoped. The list only ever contains the current
 * university's users (대학 관리자 + 국제처 담당자); the SaaS operator lives in the
 * /admin console. No USE_MOCK branch — always hits the backend.
 */

export async function getUsers(): Promise<ManagedUser[]> {
  return axiosInstance.get<ManagedUser[]>("/users").then((r) => r.data);
}

/** Invite a user into the current tenant (invite-only signup entry point). */
export async function createUser(body: {
  email: string;
  name?: string;
  role?: UserRole;
  status?: UserStatus;
}): Promise<ManagedUser> {
  return axiosInstance.post<ManagedUser>("/users", body).then((r) => r.data);
}

export async function getUser(id: string): Promise<UserDetail | null> {
  return axiosInstance
    .get<UserDetail>(`/users/${id}`)
    .then((r) => r.data)
    .catch(() => null);
}

export async function verifyUser(
  id: string,
  approve: boolean,
): Promise<{ id: string; status: UserStatus }> {
  return axiosInstance.patch(`/users/${id}/verify`, { approve }).then((r) => r.data);
}

export async function setUserRole(
  id: string,
  role: UserRole,
): Promise<{ id: string; role: UserRole }> {
  return axiosInstance.patch(`/users/${id}/role`, { role }).then((r) => r.data);
}

export async function setUserStatus(
  id: string,
  status: UserStatus,
): Promise<{ id: string; status: UserStatus }> {
  return axiosInstance.patch(`/users/${id}/status`, { status }).then((r) => r.data);
}
