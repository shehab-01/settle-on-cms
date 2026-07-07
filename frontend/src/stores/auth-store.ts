import { create } from "zustand";

import { MANAGER_ROLES } from "@/data/users";
import type { CurrentUser, UserRole } from "@/types/user";

/**
 * Signed-in user — hydrated from GET /auth/me (see AppShell / AdminGuard).
 * `currentUser` is null until hydrated. Anything that reads `canManageUsers`
 * (users-table, user-detail-actions) keeps working unchanged.
 */
type AuthState = {
  currentUser: CurrentUser | null;
  tenantName: string | null;
  canManageUsers: boolean;
  hydrate: (user: CurrentUser, tenantName?: string | null) => void;
  clear: () => void;
  /** dev helper to preview the app as a different role */
  setRole: (role: UserRole) => void;
};

export const useAuthStore = create<AuthState>((set, get) => ({
  currentUser: null,
  tenantName: null,
  canManageUsers: false,
  hydrate: (user, tenantName = null) =>
    set({
      currentUser: user,
      tenantName,
      canManageUsers: MANAGER_ROLES.includes(user.role),
    }),
  clear: () => set({ currentUser: null, tenantName: null, canManageUsers: false }),
  setRole: (role) => {
    const u = get().currentUser;
    if (!u) return;
    set({
      currentUser: { ...u, role },
      canManageUsers: MANAGER_ROLES.includes(role),
    });
  },
}));
