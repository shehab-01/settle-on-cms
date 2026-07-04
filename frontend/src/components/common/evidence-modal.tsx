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
import { EVIDENCE_DATA } from "@/data/evidence";

/** 증빙자료 button + modal listing an indicator's evidence documents. */
export function EvidenceButton({ indicator }: { indicator: string }) {
  const docs = EVIDENCE_DATA[indicator] ?? [];

  return (
    <Dialog>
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
          {docs.map((d) => (
            <div
              key={d.name}
              className="flex items-center justify-between border-b border-slate-100 py-[11px] last:border-none"
            >
              <div>
                <div className="text-xs font-bold text-slate-800">{d.name}</div>
                <div className="mt-[3px] text-[10.5px] font-medium text-slate-400">
                  {d.ver} · 담당 {d.owner}
                </div>
              </div>
              <Pill tone={d.status === "제출완료" ? "green" : "red"}>{d.status}</Pill>
            </div>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}
