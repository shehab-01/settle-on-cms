"use client";

import * as React from "react";

import { logout } from "@/lib/api/auth";
import { useAuthStore } from "@/stores/auth-store";
import { cn } from "@/lib/utils";

export function LogoutButton({
  className,
  children,
}: {
  className?: string;
  children?: React.ReactNode;
}) {
  const [busy, setBusy] = React.useState(false);

  async function onClick() {
    setBusy(true);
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
    <button
      type="button"
      onClick={onClick}
      disabled={busy}
      className={cn(
        "rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-50 disabled:opacity-50",
        className,
      )}
    >
      {children ?? "로그아웃"}
    </button>
  );
}
