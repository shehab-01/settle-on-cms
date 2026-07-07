"use client";

import * as React from "react";

const API = process.env.NEXT_PUBLIC_API_URL;

const ERROR_MESSAGES: Record<string, string> = {
  not_invited: "초대되지 않은 계정입니다. 소속 대학 관리자 또는 운영자에게 문의하세요.",
  inactive: "비활성화된 계정입니다. 관리자에게 문의하세요.",
  email_unverified: "이메일이 인증되지 않은 Google 계정입니다.",
  invalid_state: "로그인 세션이 만료되었습니다. 다시 시도해 주세요.",
  token_exchange_failed: "Google 인증에 실패했습니다. 다시 시도해 주세요.",
};

export default function LoginPage() {
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    const code = new URLSearchParams(window.location.search).get("error");
    if (code) setError(ERROR_MESSAGES[code] ?? "로그인 중 문제가 발생했습니다.");
  }, []);

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-8 shadow-[0_2px_8px_rgba(16,24,40,.06)]">
        <div className="mb-6 flex items-center gap-2.5">
          <div className="flex size-8 items-center justify-center rounded-lg bg-blue text-sm font-extrabold text-white">
            S
          </div>
          <div>
            <div className="text-base font-bold tracking-tight text-slate-900">SettleOn</div>
            <div className="text-[11px] text-slate-400">교육국제화역량 인증관리 시스템</div>
          </div>
        </div>

        <h1 className="mb-1 text-lg font-extrabold tracking-[-.3px] text-slate-900">로그인</h1>
        <p className="mb-6 text-xs text-slate-500">
          기관에서 등록한 Google 계정으로 로그인하세요.
        </p>

        {error && (
          <div className="mb-4 rounded-lg border border-red-100 bg-red-50 px-3 py-2 text-xs font-medium text-red">
            {error}
          </div>
        )}

        <a
          href={`${API}/auth/google/login`}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
        >
          <span className="text-base font-bold text-blue">G</span>
          Google 계정으로 로그인
        </a>

        <p className="mt-6 text-center text-[11px] text-slate-400">
          계정이 없으신가요? 소속 대학 관리자에게 초대를 요청하세요.
        </p>
      </div>
    </div>
  );
}
