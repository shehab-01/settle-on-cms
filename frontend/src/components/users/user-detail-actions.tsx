"use client";

import * as React from "react";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Pill } from "@/components/common/pill";
import { verifyUser, setUserRole, setUserStatus } from "@/lib/api/users";
import { ROLE_LABELS, STATUS_LABELS, STATUS_TONE } from "@/data/users";
import { useAuthStore } from "@/stores/auth-store";
import type { UserRole, UserStatus } from "@/types/user";

const ROLES: UserRole[] = ["super_admin", "admin", "international_office_member"];

export function UserDetailActions({
  id,
  initialRole,
  initialStatus,
}: {
  id: string;
  initialRole: UserRole;
  initialStatus: UserStatus;
}) {
  const canManage = useAuthStore((s) => s.canManageUsers);
  const [role, setRole] = React.useState(initialRole);
  const [status, setStatus] = React.useState(initialStatus);

  if (!canManage) {
    return (
      <div className="flex items-center gap-2">
        <Pill tone={STATUS_TONE[status]}>{STATUS_LABELS[status]}</Pill>
      </div>
    );
  }

  function onVerify(approve: boolean) {
    verifyUser(id, approve).then((r) => setStatus(r.status));
  }
  function onRole(r: UserRole) {
    setRole(r);
    setUserRole(id, r);
  }
  function onToggle() {
    const next: UserStatus = status === "active" ? "inactive" : "active";
    setUserStatus(id, next).then((r) => setStatus(r.status));
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Pill tone={STATUS_TONE[status]}>{STATUS_LABELS[status]}</Pill>

      <Select value={role} onValueChange={(v) => onRole(v as UserRole)}>
        <SelectTrigger className="h-8 w-auto min-w-[120px] text-xs">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {ROLES.map((r) => (
            <SelectItem key={r} value={r} className="text-xs">
              {ROLE_LABELS[r]}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      {status === "pending" ? (
        <>
          <button
            onClick={() => onVerify(true)}
            className="rounded-lg bg-green px-[14px] py-[6px] text-[11.5px] font-bold text-white hover:opacity-90"
          >
            승인
          </button>
          <button
            onClick={() => onVerify(false)}
            className="rounded-lg bg-slate-100 px-[14px] py-[6px] text-[11.5px] font-bold text-slate-600 hover:bg-slate-200"
          >
            거절
          </button>
        </>
      ) : (
        <button
          onClick={onToggle}
          className="rounded-lg bg-slate-100 px-[14px] py-[6px] text-[11.5px] font-bold text-slate-600 hover:bg-slate-200"
        >
          {status === "active" ? "비활성화" : "활성화"}
        </button>
      )}
    </div>
  );
}
