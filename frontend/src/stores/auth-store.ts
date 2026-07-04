import { create } from "zustand";

import { CURRENT_USER } from "@/data/users";
import { MANAGER_ROLES } from "@/data/users";
import type { CurrentUser, UserRole } from "@/types/user";

/**
 * Signed-in user. Mocked until Google OAuth lands — at that point this store
 * gets hydrated from the real session instead of the seed constant, and
 * nothing that reads `currentUser` / `canManageUsers` has to change.
 *
 * Role-based routing isn't implemented yet (rules TBD). When it is, gating a
 * page or nav item is a one-line check against `currentUser.role`.
 */
type AuthState = {
  currentUser: CurrentUser;
  canManageUsers: boolean;
  /** dev helper to preview the app as a different role */
  setRole: (role: UserRole) => void;
};

export const useAuthStore = create<AuthState>((set) => ({
  currentUser: CURRENT_USER,
  canManageUsers: MANAGER_ROLES.includes(CURRENT_USER.role),
  setRole: (role) =>
    set({
      currentUser: { ...CURRENT_USER, role },
      canManageUsers: MANAGER_ROLES.includes(role),
    }),
}));
