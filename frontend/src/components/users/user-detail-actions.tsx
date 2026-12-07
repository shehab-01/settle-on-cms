"use client";

import * as React from "react";
import { useRouter } from "next/navigation";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Pill } from "@/components/common/pill";
import { InviteResultDialog } from "@/components/users/invite-result";
import { useTenantHref } from "@/hooks/use-tenant";
import { cancelInvite, resendInvite, setUserRole, setUserStatus } from "@/lib/api/users";
import { ROLE_LABELS, STATUS_LABELS, STATUS_TONE } from "@/data/users";
import { useAuthStore } from "@/stores/auth-store";
import type { InviteOutcome, UserRole, UserStatus } from "@/types/user";

// A tenant admin can grant these (never the platform operator role).
const ASSIGNABLE_ROLES: Exclude<UserRole, "super_admin">[] = [
  "admin",
  "international_office_member",
];

const BTN_GREY =
  "rounded-lg bg-slate-100 px-[14px] py-[6px] text-[11.5px] font-bold text-slate-600 hover:bg-slate-200";

export function UserDetailActions({
  id,
  email,
  initialRole,
  initialStatus,
  passwordSet,
}: {
  id: string;
  email: string;
  initialRole: UserRole;
  initialStatus: UserStatus;
  passwordSet: boolean;
}) {
  const router = useRouter();
  const toTenant = useTenantHref();
  const canManage = useAuthStore((s) => s.canManageUsers);
  const myId = useAuthStore((s) => s.currentUser?.id);
  const [role, setRole] = React.useState(initialRole);
  const [status, setStatus] = React.useState(initialStatus);
  const [error, setError] = React.useState<string | null>(null);
  const [resent, setResent] = React.useState<{ email: string; outcome: InviteOutcome } | null>(
    null,
  );

  if (!canManage || id === myId) {
    return (
      <div className="flex items-center gap-2">
        <Pill tone={STATUS_TONE[status]}>{STATUS_LABELS[status]}</Pill>
      </div>
    );
  }

  function run(p: Promise<unknown>) {
    setError(null);
    p.catch((e) => setError(e instanceof Error ? e.message : "요청에 실패했습니다."));
  }

  function onRole(r: UserRole) {
    run(setUserRole(id, r).then((res) => setRole(res.role)));
  }
  function onToggle() {
    const next = status === "inactive" ? "active" : "inactive";
    run(setUserStatus(id, next).then((r) => setStatus(r.status)));
  }
  function onResend() {
    run(resendInvite(id).then((outcome) => setResent({ email, outcome })));
  }
  function onCancel() {
    if (!window.confirm(`${email} 초대를 취소하고 계정을 삭제할까요?`)) return;
    run(cancelInvite(id).then(() => router.replace(toTenant("/dashboard/users"))));
  }

  return (
    <div className="flex flex-col items-end gap-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <Pill tone={STATUS_TONE[status]}>{STATUS_LABELS[status]}</Pill>

        {role !== "super_admin" && (
          <Select value={role} onValueChange={(v) => onRole(v as UserRole)}>
            <SelectTrigger className="h-8 w-auto min-w-[120px] text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {ASSIGNABLE_ROLES.map((r) => (
                <SelectItem key={r} value={r} className="text-xs">
                  {ROLE_LABELS[r]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}

        {!passwordSet && status !== "inactive" && (
          <button onClick={onResend} className={BTN_GREY}>
            초대 재발송
          </button>
        )}
        {status === "invited" ? (
          <button onClick={onCancel} className={BTN_GREY}>
            초대 취소
          </button>
        ) : (
          <button onClick={onToggle} className={BTN_GREY}>
            {status === "active" ? "비활성화" : "활성화"}
          </button>
        )}
      </div>
      {error && <p className="text-xs font-medium text-red">{error}</p>}
      <InviteResultDialog result={resent} onClose={() => setResent(null)} />
    </div>
  );
}
