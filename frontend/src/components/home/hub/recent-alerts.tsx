"use client";

import * as React from "react";

import { getNotifications } from "@/lib/api/notifications";
import type { Notification } from "@/types/student";
import { TenantLink as Link } from "@/components/common/tenant-link";

/** 최근 알림 rail card — live /notifications (visa expiry + risk + indicator alerts). */
export function RecentAlerts() {
  const [items, setItems] = React.useState<Notification[] | null>(null);

  React.useEffect(() => {
    getNotifications()
      .then(setItems)
      .catch(() => setItems([]));
  }, []);

  const preview = (items ?? []).slice(0, 5);

  return (
    <div className="rounded-xl border border-slate-100 bg-white p-[18px] shadow-[0_1px_2px_rgba(16,24,40,.05)]">
      <div className="mb-3 text-[12px] font-bold uppercase tracking-[.04em] text-slate-700">
        최근 알림
      </div>
      {items === null ? (
        <div className="py-3 text-[11.5px] font-semibold text-slate-400">불러오는 중…</div>
      ) : preview.length === 0 ? (
        <div className="py-3 text-[11.5px] font-semibold text-slate-400">새 알림이 없습니다.</div>
      ) : (
        preview.map((n) => (
          <Link
            key={n.id}
            href={n.href}
            className="flex gap-2.5 border-b border-slate-100 py-2.5 last:border-none hover:bg-slate-50"
          >
            <span className="mt-1 size-2 shrink-0 rounded-full" style={{ background: n.dot }} />
            <div className="min-w-0">
              <div className="text-[12px] font-semibold text-slate-700">{n.text}</div>
              <div className="mt-0.5 text-[10.5px] font-medium text-slate-400">{n.time}</div>
            </div>
          </Link>
        ))
      )}
    </div>
  );
}
