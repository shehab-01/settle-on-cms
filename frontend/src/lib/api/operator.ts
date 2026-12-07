import { axiosInstance } from "@/lib/api/client";
import type { InviteOutcome, ManagedUser } from "@/types/user";

/**
 * SaaS-operator console (/admin) — cross-tenant. Live only; not tenant-scoped.
 * Backend-gated to super_admin (operator.py require_operator).
 */

export type TenantSummary = {
  id: string;
  slug: string;
  name: string;
  school_type: string;
  certification_status: string;
  region: string;
  enrollment_count: number;
  domestic_avg_net_tuition: number | null;
  user_count: number;
  student_count: number;
};

export type TenantCreate = {
  slug: string;
  name: string;
  admin_email: string; // becomes the 대학 관리자 (created + emailed an invite)
  school_type?: string;
  certification_status?: string;
  region?: string;
  enrollment_count?: number;
  domestic_avg_net_tuition?: number | null;
};

export async function getTenants(): Promise<TenantSummary[]> {
  return axiosInstance.get<TenantSummary[]>("/admin/tenants").then((r) => r.data);
}

export async function createTenant(
  body: TenantCreate,
): Promise<TenantSummary & { invite: InviteOutcome }> {
  return axiosInstance.post("/admin/tenants", body).then((r) => r.data);
}

/** Re-send a tenant user's invite (e.g. the 대학 관리자 lost the email). */
export async function resendTenantInvite(
  tenantId: string,
  userId: string,
): Promise<InviteOutcome> {
  return axiosInstance
    .post<InviteOutcome>(`/admin/tenants/${tenantId}/users/${userId}/invite`)
    .then((r) => r.data);
}

export async function getTenantUsers(id: string): Promise<ManagedUser[]> {
  return axiosInstance
    .get<ManagedUser[]>(`/admin/tenants/${id}/users`)
    .then((r) => r.data);
}

export const SCHOOL_TYPE_LABELS: Record<string, string> = {
  "4YEAR": "4년제",
  COLLEGE: "전문대학",
  GRAD_SCHOOL: "대학원대학",
};

export const REGION_LABELS: Record<string, string> = {
  METRO: "수도권",
  NON_METRO: "비수도권",
};

export const CERT_LABELS: Record<string, string> = {
  CERTIFIED: "인증유지대학",
  NOT_CERTIFIED: "인증미보유",
};
