import { axiosInstance } from "@/lib/api/client";
import type { UserRole, UserStatus } from "@/types/user";

/** The signed-in user, from GET /auth/me (works for pending accounts too). */
export type Me = {
  id: string;
  name: string | null;
  email: string;
  role: UserRole;
  status: UserStatus;
  tenant_id: string | null;
  tenant_name: string | null;
  /** URL slug (settleon_key, e.g. "gangseo"). Display/UX only — not the security boundary. */
  tenant_slug: string | null;
};

export async function getMe(): Promise<Me> {
  return axiosInstance.get<Me>("/auth/me").then((r) => r.data);
}

export async function logout(): Promise<void> {
  await axiosInstance.post("/auth/logout");
}
