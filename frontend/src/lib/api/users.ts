import { USE_MOCK, mock, axiosInstance } from "@/lib/api/client";
import { USERS, buildUserDetail } from "@/data/users";
import type { ManagedUser, UserDetail, UserRole, UserStatus } from "@/types/user";

export async function getUsers(): Promise<ManagedUser[]> {
  if (USE_MOCK) return mock(USERS);
  return axiosInstance.get<ManagedUser[]>("/users").then((r) => r.data);
}

export async function getUser(id: string): Promise<UserDetail | null> {
  if (USE_MOCK) {
    const base = USERS.find((u) => u.id === id);
    return mock(base ? buildUserDetail(base) : null);
  }
  return axiosInstance.get<UserDetail>(`/users/${id}`).then((r) => r.data);
}

/**
 * Mutations. In mock mode they just echo the change back (the calling
 * component updates its own state optimistically). When the backend is live
 * these become the real PATCH endpoints and persistence happens server-side.
 */

export async function verifyUser(id: string, approve: boolean): Promise<{ id: string; status: UserStatus }> {
  const status: UserStatus = approve ? "active" : "inactive";
  if (USE_MOCK) return mock({ id, status }, 80);
  return axiosInstance.patch(`/users/${id}/verify`, { approve }).then((r) => r.data);
}

export async function setUserRole(id: string, role: UserRole): Promise<{ id: string; role: UserRole }> {
  if (USE_MOCK) return mock({ id, role }, 80);
  return axiosInstance.patch(`/users/${id}/role`, { role }).then((r) => r.data);
}

export async function setUserStatus(id: string, status: UserStatus): Promise<{ id: string; status: UserStatus }> {
  if (USE_MOCK) return mock({ id, status }, 80);
  return axiosInstance.patch(`/users/${id}/status`, { status }).then((r) => r.data);
}
