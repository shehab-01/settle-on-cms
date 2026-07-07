"use client";

import * as React from "react";

import { getMe } from "@/lib/api/auth";
import { LogoutButton } from "@/components/auth/logout-button";

export default function PendingPage() {
  const [who, setWho] = React.useState<string>("");

  React.useEffect(() => {
    getMe()
      .then((m) => setWho(m.name ?? m.email))
      .catch(() => {});
  }, []);

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-[0_2px_8px_rgba(16,24,40,.06)]">
        <div className="mx-auto mb-4 flex size-12 items-center justify-center rounded-full bg-amber-50 text-xl">
          ⏳
        </div>
        <h1 className="mb-1.5 text-lg font-extrabold tracking-[-.3px] text-slate-900">
          관리자 승인 대기 중
        </h1>
        <p className="text-xs leading-relaxed text-slate-500">
          {who ? `${who} 님의 ` : ""}계정이 생성되었습니다. 대학 관리자가 승인하면
          대시보드에 접근할 수 있습니다. 승인 후 다시 로그인해 주세요.
        </p>
        <div className="mt-6">
          <LogoutButton>로그아웃</LogoutButton>
        </div>
      </div>
    </div>
  );
}
