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
import { InviteResult, InviteResultDialog } from "@/components/users/invite-result";
import {
  getUsers,
  setUserRole,
  setUserStatus,
  inviteUser,
  resendInvite,
  cancelInvite,
} from "@/lib/api/users";
import {
  ROLE_LABELS,
  ROLE_TONE,
  STATUS_LABELS,
  STATUS_TONE,
} from "@/data/users";
import { useAuthStore } from "@/stores/auth-store";
import type { InviteOutcome, ManagedUser, UserRole } from "@/types/user";

const COLUMNS: Column[] = [
  { header: "이름" },
  { header: "이메일" },
  { header: "역할" },
  { header: "상태" },
  { header: "최근 로그인" },
  { header: "관리" },
];

// A tenant admin can grant these (never the platform operator role).
const ASSIGNABLE_ROLES: Exclude<UserRole, "super_admin">[] = [
  "admin",
  "international_office_member",
];

const BTN_GREY =
  "rounded-[7px] bg-slate-100 px-[11px] py-[5px] text-[10.5px] font-bold text-slate-600 hover:bg-slate-200 disabled:opacity-50";

export function UsersTable() {
  const [rows, setRows] = React.useState<ManagedUser[]>([]);
  const [inviteOpen, setInviteOpen] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [resent, setResent] = React.useState<{ email: string; outcome: InviteOutcome } | null>(
    null,
  );
  const canManage = useAuthStore((s) => s.canManageUsers);
  const myId = useAuthStore((s) => s.currentUser?.id);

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

  function run(p: Promise<unknown>) {
    setError(null);
    p.catch((e) => setError(e instanceof Error ? e.message : "요청에 실패했습니다."));
  }

  function onRole(id: string, role: UserRole) {
    run(setUserRole(id, role).then((res) => patch(id, { role: res.role })));
  }
  function onToggle(u: ManagedUser) {
    const status = u.status === "inactive" ? "active" : "inactive";
    run(setUserStatus(u.id, status).then((res) => patch(u.id, { status: res.status })));
  }
  function onResend(u: ManagedUser) {
    run(resendInvite(u.id).then((outcome) => setResent({ email: u.email, outcome })));
  }
  function onCancel(u: ManagedUser) {
    if (!window.confirm(`${u.email} 초대를 취소하고 계정을 삭제할까요?`)) return;
    run(cancelInvite(u.id).then(() => setRows((rs) => rs.filter((r) => r.id !== u.id))));
  }

  return (
    <>
      {canManage && (
        <div className="mb-3 flex justify-end">
          <Dialog open={inviteOpen} onOpenChange={setInviteOpen}>
            <DialogTrigger asChild>
              <Button size="sm">＋ 사용자 초대</Button>
            </DialogTrigger>
            {inviteOpen && (
              <InviteUserDialog
                onCreated={refresh}
                onClose={() => setInviteOpen(false)}
              />
            )}
          </Dialog>
        </div>
      )}

      {error && (
        <div className="mb-3 rounded-lg border border-red-100 bg-red-50 px-3 py-2 text-xs font-medium text-red">
          {error}
        </div>
      )}

      <DataTable
        columns={COLUMNS}
        rows={rows}
        unit="명"
        renderRow={(u) => {
          const isMe = u.id === myId;
          const editable = canManage && !isMe;
          return (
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
                  {isMe && <span className="text-[10.5px] font-semibold text-slate-400">(나)</span>}
                </Link>
              </td>
              <td className="text-slate-500">{u.email}</td>
              <td>
                {editable && u.role !== "super_admin" ? (
                  <Select value={u.role} onValueChange={(v) => onRole(u.id, v as UserRole)}>
                    <SelectTrigger className="h-7 w-auto min-w-[110px] text-xs">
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
                  {editable && !u.passwordSet && u.status !== "inactive" && (
                    <button onClick={() => onResend(u)} className={BTN_GREY}>
                      초대 재발송
                    </button>
                  )}
                  {editable && u.status === "invited" && (
                    <button onClick={() => onCancel(u)} className={BTN_GREY}>
                      초대 취소
                    </button>
                  )}
                  {editable && u.status !== "invited" && (
                    <button onClick={() => onToggle(u)} className={BTN_GREY}>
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
          );
        }}
      />

      <InviteResultDialog result={resent} onClose={() => setResent(null)} />
    </>
  );
}

function InviteUserDialog({
  onCreated,
  onClose,
}: {
  onCreated: () => void;
  onClose: () => void;
}) {
  const [email, setEmail] = React.useState("");
  const [name, setName] = React.useState("");
  const [role, setRole] = React.useState<Exclude<UserRole, "super_admin">>(
    "international_office_member",
  );
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [result, setResult] = React.useState<{ email: string; outcome: InviteOutcome } | null>(
    null,
  );

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!email.trim() || !email.includes("@")) {
      setError("유효한 이메일을 입력하세요.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const created = await inviteUser({
        email: email.trim().toLowerCase(),
        name: name.trim() || undefined,
        role,
      });
      setResult({ email: created.email, outcome: created.invite });
      onCreated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "초대에 실패했습니다.");
    } finally {
      setSaving(false);
    }
  }

  if (result) {
    return (
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>초대 완료</DialogTitle>
        </DialogHeader>
        <InviteResult email={result.email} outcome={result.outcome} />
        <DialogFooter>
          <Button onClick={onClose}>확인</Button>
        </DialogFooter>
      </DialogContent>
    );
  }

  return (
    <DialogContent className="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>사용자 초대</DialogTitle>
      </DialogHeader>

      <form onSubmit={submit} className="grid gap-3.5" noValidate>
        <p className="text-xs leading-relaxed text-slate-500">
          입력한 이메일로 초대 링크를 보냅니다. 받은 사람이 링크에서 비밀번호를 설정하면 계정이
          활성화됩니다.
        </p>
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">이메일</Label>
          <Input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="user@univ.ac.kr"
            autoFocus
          />
        </div>
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">이름 (선택)</Label>
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="예: 김담당" />
        </div>
        <div className="grid gap-1.5">
          <Label className="text-xs font-semibold text-slate-500">역할</Label>
          <Select
            value={role}
            onValueChange={(v) => setRole(v as Exclude<UserRole, "super_admin">)}
          >
            <SelectTrigger className="h-8 text-sm">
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
        </div>

        {error && <p className="text-xs font-medium text-red">{error}</p>}

        <DialogFooter>
          <Button type="submit" disabled={saving}>
            {saving ? "초대 중…" : "초대 메일 보내기"}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  );
}
