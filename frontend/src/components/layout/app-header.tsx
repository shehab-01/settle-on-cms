"use client";

import { Menu, Building2 } from "lucide-react";

import { GlobalSearch } from "./global-search";
import { NotificationBell } from "./notification-bell";
import { UserChip } from "./user-chip";
import { LogoutButton } from "@/components/auth/logout-button";
import { useAuthStore } from "@/stores/auth-store";
import { ROLE_LABELS } from "@/data/users";

type AppHeaderProps = {
  onOpenMobileNav: () => void;
  onOpenHelp: () => void;
};

export function AppHeader({ onOpenMobileNav, onOpenHelp }: AppHeaderProps) {
  const user = useAuthStore((s) => s.currentUser);
  const tenantName = useAuthStore((s) => s.tenantName);
  return (
    <header className="z-30 flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 md:px-6">
      {/* brand */}
      <div className="flex items-center gap-[10px]">
        <button
          onClick={onOpenMobileNav}
          aria-label="메뉴 열기"
          className="flex size-8 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 md:hidden"
        >
          <Menu className="size-5" />
        </button>
        <div className="flex size-[26px] items-center justify-center rounded-[7px] bg-blue text-[13px] font-extrabold tracking-tight text-white">
          S
        </div>
        <span className="text-[15.5px] font-bold tracking-tight text-slate-900">
          SettleOn
        </span>
        <span className="ml-0.5 hidden border-l border-slate-200 pl-[10px] text-[11.5px] font-medium text-slate-400 lg:inline">
          교육국제화역량 인증관리 시스템
        </span>
      </div>

      {/* center search (hidden on small screens) */}
      <div className="hidden md:block">
        <GlobalSearch />
      </div>

      {/* right cluster */}
      <div className="flex items-center gap-[14px]">
        <button
          onClick={onOpenHelp}
          title="시작 가이드 다시보기"
          aria-label="도움말"
          className="hidden size-[34px] items-center justify-center rounded-full border border-slate-200 bg-slate-50 text-[13px] font-extrabold text-slate-500 transition hover:bg-slate-100 sm:flex"
        >
          ?
        </button>
        {tenantName && (
          <span className="hidden items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-3 py-[5px] text-xs font-bold text-slate-700 md:inline-flex">
            <Building2 className="size-3.5 text-slate-400" />
            {tenantName}
          </span>
        )}
        <NotificationBell />
        <UserChip
          initial={user?.name?.[0] ?? "U"}
          name={user?.name ?? "사용자"}
          role={user ? ROLE_LABELS[user.role] : "…"}
        />
        <LogoutButton className="hidden sm:inline-flex" />
      </div>
    </header>
  );
}
