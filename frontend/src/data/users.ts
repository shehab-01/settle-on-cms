import type {
  ManagedUser,
  UserDetail,
  UserRole,
  UserStatus,
  CurrentUser,
} from "@/types/user";
import type { PillTone } from "@/components/common/pill";

export const ROLE_LABELS: Record<UserRole, string> = {
  super_admin: "최고관리자",
  admin: "관리자",
  international_office_member: "국제처 담당자",
};

export const ROLE_TONE: Record<UserRole, PillTone> = {
  super_admin: "purple",
  admin: "blue",
  international_office_member: "slate",
};

export const STATUS_LABELS: Record<UserStatus, string> = {
  invited: "초대됨",
  active: "활성",
  inactive: "비활성",
};

export const STATUS_TONE: Record<UserStatus, PillTone> = {
  invited: "amber",
  active: "green",
  inactive: "slate",
};

/** roles that can manage (verify / change / deactivate) other users */
export const MANAGER_ROLES: UserRole[] = ["super_admin", "admin"];

export const USERS: ManagedUser[] = [
  { id: "u1", name: "김국제", email: "kim@ksu.ac.kr", role: "super_admin", status: "active", office: "국제처", initial: "김", createdAt: "2025.03.01", lastLogin: "2026.06.25 09:12", passwordSet: true },
  { id: "u2", name: "이담당", email: "lee@ksu.ac.kr", role: "admin", status: "active", office: "국제처", initial: "이", createdAt: "2025.03.05", lastLogin: "2026.06.24 17:40", passwordSet: true },
  { id: "u3", name: "박담당", email: "park@ksu.ac.kr", role: "international_office_member", status: "active", office: "국제처", initial: "박", createdAt: "2025.04.10", lastLogin: "2026.06.25 08:55", passwordSet: true },
  { id: "u4", name: "최담당", email: "choi@ksu.ac.kr", role: "international_office_member", status: "active", office: "국제처", initial: "최", createdAt: "2025.09.01", lastLogin: "2026.06.20 14:02", passwordSet: true },
  { id: "u5", name: "정신입", email: "jung@ksu.ac.kr", role: "international_office_member", status: "invited", office: "국제처", initial: "정", createdAt: "2026.06.24", lastLogin: "-", passwordSet: false },
  { id: "u6", name: "한신규", email: "han@ksu.ac.kr", role: "international_office_member", status: "invited", office: "국제처", initial: "한", createdAt: "2026.06.25", lastLogin: "-", passwordSet: false },
  { id: "u7", name: "오비활", email: "oh@ksu.ac.kr", role: "international_office_member", status: "inactive", office: "국제처", initial: "오", createdAt: "2025.05.20", lastLogin: "2026.02.11 10:20", passwordSet: true },
];

const ACTIVITY_POOL = [
  "로그인",
  "학생 명단 조회",
  "TOPIK 성적 일괄 업로드",
  "불법체류율 알림 발송 (21명)",
  "학생 상담 이력 등록",
  "대학 기준 설정 변경",
  "증빙자료 제출",
];

/** deterministic detail derived from a base user */
export function buildUserDetail(user: ManagedUser): UserDetail {
  const isManager = MANAGER_ROLES.includes(user.role);
  const count = user.status === "invited" ? 1 : isManager ? 6 : 4;
  const activities = ACTIVITY_POOL.slice(0, count).map((action, i) => ({
    id: `${user.id}-a${i}`,
    datetime: `2026.06.${String(25 - i).padStart(2, "0")} ${String(9 + i).padStart(2, "0")}:15`,
    action,
  }));
  const loginHistory =
    user.status === "invited"
      ? []
      : [
          { datetime: user.lastLogin, ip: "203.0.113.5", device: "Chrome · macOS" },
          { datetime: "2026.06.20 09:03", ip: "203.0.113.5", device: "Chrome · macOS" },
          { datetime: "2026.06.15 13:47", ip: "203.0.113.22", device: "Safari · iOS" },
        ];
  return {
    ...user,
    phone: "010-****-" + (1000 + Number(user.id.replace(/\D/g, "")) * 7).toString().slice(-4),
    activities,
    loginHistory,
  };
}

/** mock signed-in user (seed data only; the real one comes from /auth/me) */
export const CURRENT_USER: CurrentUser = {
  id: "u1",
  name: "김국제",
  email: "kim@ksu.ac.kr",
  role: "super_admin",
};
