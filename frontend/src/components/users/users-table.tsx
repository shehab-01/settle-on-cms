"use client";

import * as React from "react";

import { TenantLink as Link } from "@/components/common/tenant-link";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { DataTable, type Column } from "@/components/common/data-table";
import { Pill } from "@/components/common/pill";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  getUsers,
  verifyUser,
  setUserRole,
  setUserStatus,
  createUser,
} from "@/lib/api/users";
import {
  ROLE_LABELS,
  ROLE_TONE,
  STATUS_LABELS,
  STATUS_TONE,
} from "@/data/users";
import { useAuthStore } from "@/stores/auth-store";
import type { ManagedUser, UserRole, UserStatus } from "@/types/user";

const COLUMNS: Column[] = [
  { header: "이름" },
  { header: "이메일" },
  { header: "역할" },
  { header: "상태" },
  { header: "최근 로그인" },
  { header: "관리" },
];

const ROLES: UserRole[] = ["super_admin", "admin", "international_office_member"];
// A tenant admin can invite these (never a platform operator).
const INVITE_ROLES: UserRole[] = ["admin", "international_office_member"];
const INVITE_STATUSES: UserStatus[] = ["active", "pending"];

export function UsersTable() {
  const [rows, setRows] = React.useState<ManagedUser[]>([]);
  const [inviteOpen, setInviteOpen] = React.useState(false);
  const canManage = useAuthStore((s) => s.canManageUsers);

  const refresh = React.useCallback(() => {
    getUsers()
      .then(setRows)
      .catch(() => setRows([]));
  }, []);

  React.useEffect(() => {
    refresh();
  }, [refresh]);

  function patch(id: string, changes: Partial<ManagedUser>) {
    setRows((rs) => rs.map((u) => (u.id === id ? { ...u, ...changes } : u)));
  }

  function onVerify(id: string, approve: boolean) {
    verifyUser(id, approve).then((res) => patch(id, { status: res.status }));
  }
  function onRole(id: string, role: UserRole) {
    setUserRole(id, role).then((res) => patch(id, { role: res.role }));
  }
  function onToggle(u: ManagedUser) {
    const status = u.status === "active" ? "inactive" : "active";
    setUserStatus(u.id, status).then((res) => patch(u.id, { status: res.status }));
  }

  return (
    <>
      {canManage && (
        <div className="mb-3 flex justify-end">
          <Dialog open={inviteOpen} onOpenChange={setInviteOpen}>
            <DialogTrigger asChild>
              <Button size="sm">＋ 사용자 초대</Button>
            </DialogTrigger>
            <InviteUserDialog
              onCreated={() => {
                setInviteOpen(false);
                refresh();
              }}
            />
          </Dialog>
        </div>
      )}

      <DataTable
        columns={COLUMNS}
        rows={rows}
        unit="명"
        renderRow={(u) => (
          <>
            <td>
              <Link
                href={`/dashboard/users/${u.id}`}
                className="inline-flex items-center gap-2 font-bold text-slate-800 hover:text-blue"
              >
                <span className="flex size-6 items-center justify-center rounded-full bg-slate-700 text-[11px] font-bold text-white">
                  {u.initial}
                </span>
                {u.name}
              </Link>
            </td>
            <td className="text-slate-500">{u.email}</td>
            <td>
              {canManage ? (
                <Select value={u.role} onValueChange={(v) => onRole(u.id, v as UserRole)}>
                  <SelectTrigger className="h-7 w-auto min-w-[110px] text-xs">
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
              ) : (
                <Pill tone={ROLE_TONE[u.role]}>{ROLE_LABELS[u.role]}</Pill>
              )}
            </td>
            <td>
              <Pill tone={STATUS_TONE[u.status]}>{STATUS_LABELS[u.status]}</Pill>
            </td>
            <td>{u.lastLogin}</td>
            <td>
              <div className="flex flex-wrap items-center gap-1.5">
                {canManage && u.status === "pending" && (
                  <>
                    <button
                      onClick={() => onVerify(u.id, true)}
                      className="rounded-[7px] bg-green px-[11px] py-[5px] text-[10.5px] font-bold text-white hover:opacity-90"
                    >
                      승인
                    </button>
                    <button
                      onClick={() => onVerify(u.id, false)}
                      className="rounded-[7px] bg-slate-100 px-[11px] py-[5px] text-[10.5px] font-bold text-slate-600 hover:bg-slate-200"
                    >
                      거절
                    </button>
                  </>
                )}
                {canManage && u.status !== "pending" && (
                  <button
                    onClick={() => onToggle(u)}
                    className="rounded-[7px] bg-slate-100 px-[11px] py-[5px] text-[10.5px] font-bold text-slate-600 hover:bg-slate-200"
                  >
                    {u.status === "active" ? "비활성화" : "활성화"}
                  </button>
                )}
                <Link
                  href={`/dashboard/users/${u.id}`}
                  className="rounded-[7px] bg-blue-lt px-[11px] py-[5px] text-[10.5px] font-bold text-blue hover:bg-blue-md"
                >
                  상세
                </Link>
              </div>
            </td>
          </>
        )}
      />
    </>
  );
}

function InviteUserDialog({ onCreated }: { onCreated: () => void }) {
  const [email, setEmail] = React.useState("");
  const [name, setName] = React.useState("");
  const [role, setRole] = React.useState<UserRole>("international_office_member");
  const [status, setStatus] = React.useState<UserStatus>("active");
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function submit() {
    if (!email.trim() || !email.includes("@")) {
      setError("유효한 이메일을 입력하세요.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await createUser({
        email: email.trim().toLowerCase(),
        name: name.trim() || undefined,
        role,
        status,
      });
      onCreated();
    } catch (e) {
      setError(e instanceof Error ? e.message : "초대에 실패했습니다.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <DialogContent className="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>사용자 초대</DialogTitle>
      </DialogHeader>

      <div className="grid gap-3.5">
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">이메일 (Google)</Label>
          <Input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="user@univ.ac.kr"
          />
        </div>
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">이름 (선택)</Label>
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="예: 김담당" />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">역할</Label>
            <Select value={role} onValueChange={(v) => setRole(v as UserRole)}>
              <SelectTrigger className="h-8 text-sm">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {INVITE_ROLES.map((r) => (
                  <SelectItem key={r} value={r} className="text-xs">
                    {ROLE_LABELS[r]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="grid gap-1.5">
            <Label className="text-xs font-semibold text-slate-500">초기 상태</Label>
            <Select value={status} onValueChange={(v) => setStatus(v as UserStatus)}>
              <SelectTrigger className="h-8 text-sm">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {INVITE_STATUSES.map((s) => (
                  <SelectItem key={s} value={s} className="text-xs">
                    {STATUS_LABELS[s]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        {error && <p className="text-xs font-medium text-red">{error}</p>}
      </div>

      <DialogFooter>
        <Button onClick={submit} disabled={saving}>
          {saving ? "초대 중…" : "초대"}
        </Button>
      </DialogFooter>
    </DialogContent>
  );
}
