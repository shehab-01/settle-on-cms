import { AdminGuard } from "@/components/auth/admin-guard";
import { LogoutButton } from "@/components/auth/logout-button";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-800">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3.5">
          <div className="flex items-center gap-2.5">
            <span className="text-sm font-extrabold tracking-[-.3px]">
              SettleOn <span className="text-blue">운영 콘솔</span>
            </span>
            <span className="rounded-full bg-purple-100 px-2 py-0.5 text-[10.5px] font-bold text-purple-700">
              운영자 전용
            </span>
          </div>
          <LogoutButton />
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-6">
        <AdminGuard>{children}</AdminGuard>
      </main>
    </div>
  );
}
