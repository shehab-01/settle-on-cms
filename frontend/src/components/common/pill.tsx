import * as React from "react";

import { cn } from "@/lib/utils";

/**
 * Small status pill matching the HTML's `.bdg` / tag colors.
 * tones map to the {lt background, ink text} pairs from the palette.
 */
export type PillTone =
  | "green"
  | "amber"
  | "red"
  | "blue"
  | "orange"
  | "slate"
  | "purple";

const TONE: Record<PillTone, string> = {
  green: "bg-green-lt text-green",
  amber: "bg-amber-lt text-amber-ink",
  red: "bg-red-lt text-red",
  blue: "bg-blue-lt text-blue",
  orange: "bg-orange-lt text-orange",
  slate: "bg-slate-100 text-slate-500",
  purple: "bg-purple-lt text-purple",
};

type PillProps = {
  tone?: PillTone;
  className?: string;
  children: React.ReactNode;
};

export function Pill({ tone = "slate", className, children }: PillProps) {
  return (
    <span
      className={cn(
        "inline-block rounded-full px-[9px] py-[3px] text-[10.5px] font-bold",
        TONE[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}
