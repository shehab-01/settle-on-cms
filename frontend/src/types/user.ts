export type UserRole = "super_admin" | "admin" | "international_office_member";
export type UserStatus = "pending" | "active" | "inactive";

export type ManagedUser = {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  status: UserStatus;
  office: string;
  initial: string;
  createdAt: string;
  lastLogin: string;
};

export type UserActivity = { id: string; datetime: string; action: string };
export type LoginRecord = { datetime: string; ip: string; device: string };

export type UserDetail = ManagedUser & {
  phone: string;
  activities: UserActivity[];
  loginHistory: LoginRecord[];
};

/** The signed-in user (mocked until Google OAuth lands). */
export type CurrentUser = {
  id: string;
  name: string;
  email: string;
  role: UserRole;
};
