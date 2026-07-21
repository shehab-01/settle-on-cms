/**
 * Access-notice page. Auth is owned by the SettleOn parent platform (the CMS
 * trusts the ieqas_token cookie it sets), so there is no local sign-in here —
 * users who land on /login without a session are told to access via settle-on.com.
 */
export default function LoginPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-[0_2px_8px_rgba(16,24,40,.06)]">
        <div className="mb-6 flex items-center justify-center gap-2.5">
          <div className="flex size-9 items-center justify-center rounded-lg bg-blue text-base font-extrabold text-white">
            S
          </div>
          <div className="text-left">
            <div className="text-base font-bold tracking-tight text-slate-900">SettleOn</div>
            <div className="text-[11px] text-slate-400">교육국제화역량 인증관리 시스템</div>
          </div>
        </div>

        <h1 className="mb-2 text-lg font-extrabold tracking-[-.3px] text-slate-900">
          SettleOn 통합 플랫폼에서 접속해 주세요
        </h1>
        <p className="text-[13px] leading-relaxed text-slate-500">
          교육국제화 인증관리 시스템은 SettleOn 통합 플랫폼을 통해 이용하실 수 있습니다.
          <br />
          settle-on.com에서 로그인해 주세요.
        </p>

        <p className="mt-6 text-[11px] text-slate-400">
          접속에 문제가 있으신가요? 소속 대학 관리자 또는 SettleOn 운영자에게 문의하세요.
        </p>
      </div>
    </div>
  );
}
