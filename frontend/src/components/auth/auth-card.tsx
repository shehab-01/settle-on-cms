import * as React from "react";

/** Centered card shell shared by /login, /forgot-password, /invite, /reset-password. */
export function AuthCard({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle?: React.ReactNode;
  children: React.ReactNode;
  footer?: React.ReactNode;
}) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10">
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

        <h1 className="mb-1 text-lg font-extrabold tracking-[-.3px] text-slate-900">{title}</h1>
        {subtitle && <p className="mb-6 text-xs leading-relaxed text-slate-500">{subtitle}</p>}

        {children}

        {footer && <div className="mt-6 text-center text-[11px] text-slate-400">{footer}</div>}
      </div>
    </div>
  );
}

export function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div
      role="alert"
      className="mb-4 rounded-lg border border-red-100 bg-red-50 px-3 py-2 text-xs font-medium text-red"
    >
      {message}
    </div>
  );
}

export function FormNotice({ children }: { children: React.ReactNode }) {
  return (
    <div className="mb-4 rounded-lg border border-blue-100 bg-blue-50 px-3 py-2 text-xs font-medium text-blue">
      {children}
    </div>
  );
}
