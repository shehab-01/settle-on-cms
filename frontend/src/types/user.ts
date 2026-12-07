export type UserRole = "super_admin" | "admin" | "international_office_member";
/** invited = account created, invite emailed, no password set yet. */
export type UserStatus = "invited" | "active" | "inactive";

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
  /** false until the person accepts their invite (sets a password). */
  passwordSet: boolean;
};

/** Result of sending an invite. inviteUrl is only present when the email failed. */
export type InviteOutcome = {
  emailSent: boolean;
  inviteUrl: string | null;
};

export type UserActivity = { id: string; datetime: string; action: string };
export type LoginRecord = { datetime: string; ip: string; device: string };

export type UserDetail = ManagedUser & {
  phone: string;
  activities: UserActivity[];
  loginHistory: LoginRecord[];
};

/** The signed-in user (hydrated from GET /auth/me). */
export type CurrentUser = {
  id: string;
  name: string;
  email: string;
  role: UserRole;
};
