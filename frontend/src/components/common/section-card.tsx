import * as React from "react";

import { cn } from "@/lib/utils";

type SectionCardProps = {
  title?: React.ReactNode;
  /** right-aligned header content (badges, buttons) */
  action?: React.ReactNode;
  className?: string;
  bodyClassName?: string;
  children?: React.ReactNode;
};

/** Matches the HTML `.card` (white, rounded, subtle border + shadow). */
export function SectionCard({
  title,
  action,
  className,
  bodyClassName,
  children,
}: SectionCardProps) {
  return (
    <div
      className={cn(
        "rounded-xl border border-slate-100 bg-white px-5 py-[18px] shadow-[0_1px_2px_rgba(16,24,40,.05)]",
        className,
      )}
    >
      {(title || action) && (
        <div className="mb-[15px] flex items-center justify-between">
          {title && (
            <div className="text-[13.5px] font-bold tracking-tight text-slate-800">
              {title}
            </div>
          )}
          {action && <div className="flex items-center gap-2">{action}</div>}
        </div>
      )}
      <div className={bodyClassName}>{children}</div>
    </div>
  );
}
