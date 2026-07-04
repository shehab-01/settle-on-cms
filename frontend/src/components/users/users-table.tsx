"use client";

import * as React from "react";
import Link from "next/link";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { DataTable, type Column } from "@/components/common/data-table";
import { Pill } from "@/components/common/pill";
import { getUsers, verifyUser, setUserRole, setUserStatus } from "@/lib/api/users";
import {
  ROLE_LABELS,
  ROLE_TONE,
  STATUS_LABELS,
  STATUS_TONE,
} from "@/data/users";
import { useAuthStore } from "@/stores/auth-store";
import type { ManagedUser, UserRole } from "@/types/user";

const COLUMNS: Column[] = [
  { header: "이름" },
  { header: "이메일" },
  { header: "역할" },
  { header: "상태" },
  { header: "최근 로그인" },
  { header: "관리" },
];

const ROLES: UserRole[] = ["super_admin", "admin", "international_office_member"];

export function UsersTable() {
  const [rows, setRows] = React.useState<ManagedUser[]>([]);
  const canManage = useAuthStore((s) => s.canManageUsers);

  React.useEffect(() => {
    getUsers().then(setRows);
  }, []);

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
  );
}
