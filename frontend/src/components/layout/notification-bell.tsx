"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Bell } from "lucide-react";

import { getNotifications } from "@/lib/api/notifications";
import { useTenantHref } from "@/hooks/use-tenant";
import type { Notification } from "@/types/student";

export function NotificationBell() {
  const [open, setOpen] = React.useState(false);
  const [items, setItems] = React.useState<Notification[]>([]);
  const wrapRef = React.useRef<HTMLDivElement>(null);
  const router = useRouter();
  const toTenant = useTenantHref();

  React.useEffect(() => {
    getNotifications().then(setItems);
  }, []);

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
    <div ref={wrapRef} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-label="알림"
        className="relative flex size-[34px] items-center justify-center rounded-full border border-slate-200 bg-slate-50 text-slate-500 transition hover:bg-slate-100"
      >
        <Bell className="size-[15px]" />
        {items.length > 0 && (
          <span className="absolute -right-[3px] -top-[3px] flex h-4 min-w-4 items-center justify-center rounded-[10px] border-2 border-white bg-red px-[3px] text-[9px] font-extrabold text-white">
            {items.length}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 top-[calc(100%+10px)] z-[60] w-80 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-[0_12px_28px_rgba(16,24,40,.14)]">
          <div className="border-b border-slate-100 px-4 py-[13px] text-[12.5px] font-extrabold text-slate-800">
            알림
          </div>
          {items.map((n) => (
            <button
              key={n.id}
              onClick={() => go(n.href)}
              className="flex w-full gap-[10px] border-b border-slate-100 px-4 py-3 text-left last:border-none hover:bg-slate-50"
            >
              <span
                className="mt-1 size-2 shrink-0 rounded-full"
                style={{ background: n.dot }}
              />
              <div>
                <div className="text-xs font-bold text-slate-800">{n.text}</div>
                <div className="mt-0.5 text-[10.5px] font-medium text-slate-400">
                  {n.time}
                </div>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
