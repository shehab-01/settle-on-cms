import * as React from "react";

type EmptyStateProps = {
  icon?: React.ReactNode;
  title: string;
  sub?: string;
};

/** The HTML `.empty-state` (green check circle + title + sub). */
export function EmptyState({ icon = "✓", title, sub }: EmptyStateProps) {
  return (
    <div className="px-5 py-9 text-center text-slate-400">
      <div className="mx-auto mb-[14px] flex size-[42px] items-center justify-center rounded-full bg-green-lt text-lg font-extrabold text-green">
        {icon}
      </div>
      <div className="text-[13px] font-bold text-slate-700">{title}</div>
      {sub && <div className="mt-[5px] text-[11.5px] font-medium text-slate-400">{sub}</div>}
    </div>
  );
}
