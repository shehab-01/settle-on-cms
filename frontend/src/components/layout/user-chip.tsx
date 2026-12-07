"use client";

import * as React from "react";
import { ChevronDown, KeyRound, LogOut } from "lucide-react";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { ChangePasswordDialog } from "@/components/auth/change-password-dialog";
import { logout } from "@/lib/api/auth";
import { useAuthStore } from "@/stores/auth-store";

type UserChipProps = {
  initial: string;
  name: string;
  role: string;
  email?: string;
};

/** Header account chip → menu with 비밀번호 변경 / 로그아웃. */
export function UserChip({ initial, name, role, email }: UserChipProps) {
  const [pwOpen, setPwOpen] = React.useState(false);

  async function onLogout() {
    try {
      await logout();
    } catch {
      /* clear client state + redirect regardless */
    } finally {
      useAuthStore.getState().clear();
      window.location.href = "/login?reason=logged_out";
    }
  }

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button
            type="button"
            className="flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 py-[5px] pl-[6px] pr-[10px] transition hover:bg-slate-100"
          >
            <Avatar className="size-6">
              <AvatarFallback className="bg-slate-700 text-[11px] font-bold text-white">
                {initial}
              </AvatarFallback>
            </Avatar>
            <span className="text-xs font-semibold text-slate-700">{name}</span>
            <span className="rounded-full bg-blue-lt px-[9px] py-[2px] text-[10.5px] font-bold text-blue">
              {role}
            </span>
            <ChevronDown className="size-3.5 text-slate-400" />
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-56">
          <DropdownMenuLabel className="font-normal">
            <div className="text-xs font-semibold text-slate-800">{name}</div>
            {email && <div className="truncate text-[11px] text-slate-400">{email}</div>}
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={() => setPwOpen(true)} className="text-xs">
            <KeyRound className="size-3.5" />
            비밀번호 변경
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={onLogout} className="text-xs">
            <LogOut className="size-3.5" />
            로그아웃
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <ChangePasswordDialog open={pwOpen} onOpenChange={setPwOpen} />
    </>
  );
}
