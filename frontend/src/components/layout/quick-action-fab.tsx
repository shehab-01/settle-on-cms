"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Plus, UserPlus, Send, ClipboardList, FileCheck } from "lucide-react";

import { useTenantHref } from "@/hooks/use-tenant";
import { cn } from "@/lib/utils";

const ACTIONS = [
  { icon: UserPlus, label: "학생 등록", href: "/dashboard/upload" },
  { icon: Send, label: "메시지 발송", href: "/dashboard/illegal-stay/alert" },
  { icon: ClipboardList, label: "상담 등록", href: "/dashboard/operations/counsel" },
  { icon: FileCheck, label: "증빙 확인", href: "/dashboard/operations" },
];

export function QuickActionFab() {
  const [open, setOpen] = React.useState(false);
  const router = useRouter();
  const toTenant = useTenantHref();
  const wrapRef = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    function onClick(e: MouseEvent) {
      if (!wrapRef.current?.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  function go(href: string) {
    setOpen(false);
    router.push(toTenant(href));
  }

  return (
    <div
      ref={wrapRef}
      className="fixed bottom-7 right-7 z-[90] flex flex-col items-end gap-2.5"
    >
      {open && (
        <div className="mb-0.5 flex flex-col gap-2.5">
          {ACTIONS.map((a) => (
            <button
              key={a.label}
              onClick={() => go(a.href)}
              className="flex animate-in fade-in-0 slide-in-from-bottom-1 items-center gap-2.5 rounded-3xl border border-slate-200 bg-white py-[9px] pl-[9px] pr-4 shadow-[0_2px_6px_rgba(16,24,40,.06)] transition hover:bg-slate-50"
            >
              <span className="flex size-[30px] items-center justify-center rounded-full bg-blue-lt text-blue">
                <a.icon className="size-[15px]" />
              </span>
              <span className="whitespace-nowrap text-xs font-bold text-slate-700">{a.label}</span>
            </button>
          ))}
        </div>
      )}

      <button
        onClick={() => setOpen((o) => !o)}
        aria-label="빠른 작업"
        className={cn(
          "flex size-[54px] items-center justify-center rounded-full bg-blue text-white shadow-[0_8px_20px_rgba(59,91,219,.35)] transition hover:brightness-110",
          open && "rotate-45",
        )}
      >
        <Plus className="size-6" strokeWidth={2.5} />
      </button>
    </div>
  );
}
