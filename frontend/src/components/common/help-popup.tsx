"use client";

import * as React from "react";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

/** A small ? (or ⓘ) that opens an explanation: one large line, then label and text pairs (WO-H6, H7, H8). */
export function HelpPopup({
  title,
  summary,
  rows = [],
  icon = "?",
  className,
}: {
  title: string;
  summary: string;
  rows?: [string, string][];
  icon?: "?" | "i";
  className?: string;
}) {
  const [open, setOpen] = React.useState(false);
  return (
    <>
      <button
        type="button"
        aria-label={`${title} 설명`}
        title="설명 보기"
        onClick={() => setOpen(true)}
        className={cn(
          "inline-flex size-[18px] shrink-0 items-center justify-center rounded-full border border-blue-md bg-white text-[11px] font-bold leading-none text-blue transition hover:bg-blue hover:text-white",
          icon === "i" && "size-[15px] font-serif text-[10px] italic",
          className,
        )}
      >
        {icon}
      </button>
      {open && (
        <Dialog open onOpenChange={setOpen}>
          <DialogContent className="z-[96] max-h-[85vh] overflow-y-auto sm:max-w-[540px]">
            <DialogHeader>
              <DialogTitle className="pr-8 text-[13px] font-bold text-slate-500">{title}</DialogTitle>
              <DialogDescription className="text-[17px] font-bold leading-[1.6] text-slate-900">{summary}</DialogDescription>
            </DialogHeader>
            {rows.length > 0 && (
              <dl className="divide-y divide-slate-100 border-t border-slate-100 text-[12.5px] leading-[1.7]">
                {rows.map(([label, text]) => (
                  <div key={label} className="grid grid-cols-[128px_1fr] gap-3 py-2">
                    <dt className="font-bold text-slate-500">{label}</dt>
                    <dd className="font-medium text-slate-800">{text}</dd>
                  </div>
                ))}
              </dl>
            )}
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}
