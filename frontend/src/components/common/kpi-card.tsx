import * as React from "react";

import { cn } from "@/lib/utils";

type ValueTone = "default" | "warn" | "good" | "bad";

const VALUE_TONE: Record<ValueTone, string> = {
  default: "text-slate-900",
  warn: "text-amber",
  good: "text-green",
  bad: "text-red",
};

type KpiTag = { label: string; tone: "pass" | "caution" | "danger" | "neu" };

const TAG_TONE: Record<KpiTag["tone"], string> = {
  pass: "bg-green-lt text-green",
  caution: "bg-amber-lt text-amber-ink",
  danger: "bg-red-lt text-red",
  neu: "bg-slate-100 text-slate-500",
};

type KpiCardProps = {
  label: string;
  value: React.ReactNode;
  valueTone?: ValueTone;
  /** override the default 27px value size, e.g. "text-[19px]" */
  valueClassName?: string;
  sub?: React.ReactNode;
  tag?: KpiTag;
  className?: string;
};

export function KpiCard({
  label,
  value,
  valueTone = "default",
  valueClassName,
  sub,
  tag,
  className,
}: KpiCardProps) {
  return (
    <div
      className={cn(
        "rounded-xl border border-slate-100 bg-white px-[18px] py-4 shadow-[0_1px_2px_rgba(16,24,40,.05)]",
        className,
      )}
    >
      <div className="mb-1.5 text-[11.5px] font-semibold tracking-[.01em] text-slate-400">
        {label}
      </div>
      <div
        className={cn(
          "text-[27px] font-extrabold leading-none tracking-[-.5px]",
          VALUE_TONE[valueTone],
          valueClassName,
        )}
      >
        {value}
      </div>
      {sub && <div className="mt-1.5 text-[11px] font-medium text-slate-400">{sub}</div>}
      {tag && (
        <span
          className={cn(
            "mt-[9px] inline-flex items-center gap-[3px] rounded-full px-[9px] py-[3px] text-[10.5px] font-bold",
            TAG_TONE[tag.tone],
          )}
        >
          {tag.label}
        </span>
      )}
    </div>
  );
}

export function KpiGrid({
  cols = 3,
  className,
  children,
}: {
  cols?: 2 | 3 | 4;
  className?: string;
  children: React.ReactNode;
}) {
  const colClass =
    cols === 4
      ? "sm:grid-cols-2 lg:grid-cols-4"
      : cols === 3
        ? "sm:grid-cols-3"
        : "sm:grid-cols-2";
  return (
    <div className={cn("mb-[18px] grid grid-cols-1 gap-[14px]", colClass, className)}>
      {children}
    </div>
  );
}
