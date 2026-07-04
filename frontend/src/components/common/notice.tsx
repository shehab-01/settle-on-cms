import * as React from "react";

import { cn } from "@/lib/utils";

export type NoticeTone = "warn" | "info" | "good" | "danger";

const TONE: Record<NoticeTone, string> = {
  warn: "bg-amber-lt border-amber text-amber-ink",
  info: "bg-blue-lt border-blue text-blue",
  good: "bg-green-lt border-green text-green",
  danger: "bg-red-lt border-red text-red",
};

/** The HTML `.notice` left-bordered callout. */
export function Notice({
  tone = "info",
  className,
  children,
}: {
  tone?: NoticeTone;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      className={cn(
        "mt-3 rounded-md border-l-[3px] px-[14px] py-[10px] text-xs font-medium leading-[1.6]",
        TONE[tone],
        className,
      )}
    >
      {children}
    </div>
  );
}
