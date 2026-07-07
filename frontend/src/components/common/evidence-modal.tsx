"use client";

import * as React from "react";

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Pill } from "@/components/common/pill";
import { getEvidence, type EvidenceRow } from "@/lib/api/evidence";

/** 증빙자료 button + modal listing an indicator's evidence documents (live /evidence). */
export function EvidenceButton({ indicator }: { indicator: string }) {
  const [docs, setDocs] = React.useState<EvidenceRow[] | null>(null);

  function onOpenChange(open: boolean) {
    if (open && docs === null) {
      getEvidence()
        .then((r) => setDocs(r.items.filter((i) => i.indicator === indicator)))
        .catch(() => setDocs([]));
    }
  }

  return (
    <Dialog onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <button className="rounded-full border border-slate-200 bg-white px-[14px] py-[6px] text-[11.5px] font-bold text-slate-600 transition hover:bg-slate-50">
          증빙자료
        </button>
      </DialogTrigger>
      <DialogContent className="w-[460px] max-w-[92vw]">
        <DialogHeader>
          <DialogTitle className="text-[13.5px] font-bold text-slate-800">
            {indicator} — 증빙자료
          </DialogTitle>
        </DialogHeader>
        <div>
          {docs === null ? (
            <div className="py-6 text-center text-xs text-slate-400">불러오는 중…</div>
          ) : docs.length === 0 ? (
            <div className="py-6 text-center text-xs text-slate-400">
              등록된 증빙자료가 없습니다.
            </div>
          ) : (
            docs.map((d) => (
              <div
                key={d.id}
                className="flex items-center justify-between border-b border-slate-100 py-[11px] last:border-none"
              >
                <div>
                  <div className="text-xs font-bold text-slate-800">{d.title}</div>
                  <div className="mt-[3px] text-[10.5px] font-medium text-slate-400">
                    {d.version} · 담당 {d.manager}
                  </div>
                </div>
                <Pill tone={d.tone}>{d.status_label}</Pill>
              </div>
            ))
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
