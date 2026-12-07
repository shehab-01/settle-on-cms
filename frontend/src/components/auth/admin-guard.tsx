"use client";

import * as React from "react";
import { useRouter } from "next/navigation";

import { getMe } from "@/lib/api/auth";
import { useAuthStore } from "@/stores/auth-store";

/**
 * Client gate for the operator console (/admin — outside AppShell, so it needs
 * its own hydration + role check). Backend require_operator is the real gate;
 * this is UX (bounce non-operators before they see anything).
 */
export function AdminGuard({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [ok, setOk] = React.useState(false);

  React.useEffect(() => {
    getMe()
      .then((me) => {
        if (me.role !== "super_admin") {
          router.replace("/dashboard");
          return;
        }
        useAuthStore.getState().hydrate(
          {
            id: me.id,
            name: me.name ?? me.email,
            email: me.email,
            role: me.role,
          },
          me.tenant_name,
        );
        setOk(true);
      })
      .catch(() => router.replace("/login?next=%2Fadmin"));
  }, [router]);

  if (!ok) {
    return <div className="p-10 text-sm text-slate-400">확인 중…</div>;
  }
  return <>{children}</>;
}
