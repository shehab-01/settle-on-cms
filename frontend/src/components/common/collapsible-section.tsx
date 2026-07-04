"use client";

import * as React from "react";
import { ChevronDown } from "lucide-react";

import { cn } from "@/lib/utils";

type CollapsibleSectionProps = {
  label: string;
  defaultOpen?: boolean;
  children: React.ReactNode;
  className?: string;
};

/** The HTML's `.collapsible-head` + `.collapsible-body` pattern. */
export function CollapsibleSection({
  label,
  defaultOpen = true,
  children,
  className,
}: CollapsibleSectionProps) {
  const [open, setOpen] = React.useState(defaultOpen);

  return (
    <div className={className}>
      <button
        onClick={() => setOpen((o) => !o)}
        className="mb-[10px] flex items-center gap-2 py-0.5 text-[10px] font-bold uppercase tracking-[.07em] text-slate-400"
      >
        <ChevronDown
          className={cn(
            "size-3 text-slate-400 transition-transform",
            !open && "-rotate-90",
          )}
        />
        {label}
      </button>
      <div
        className={cn(
          "grid transition-all duration-200",
          open ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0",
        )}
      >
        <div className="min-h-0 overflow-hidden">{children}</div>
      </div>
    </div>
  );
}
