"use client";

import * as React from "react";

import { cn } from "@/lib/utils";

export type Column = { header: string; className?: string };

type DataTableProps<T> = {
  columns: Column[];
  rows: T[];
  renderRow: (row: T, index: number) => React.ReactNode;
  pageSize?: number;
  initialCount?: number;
  /** unit shown in the footer count, e.g. "명" or "건" */
  unit?: string;
  title?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
};

export function DataTable<T>({
  columns,
  rows,
  renderRow,
  pageSize = 10,
  initialCount = 10,
  unit = "명",
  title,
  action,
  className,
}: DataTableProps<T>) {
  const [count, setCount] = React.useState(initialCount);
  const visible = rows.slice(0, count);
  const hasMore = count < rows.length;

  return (
    <div
      className={cn(
        "mb-4 rounded-xl border border-slate-100 bg-white px-5 py-[18px] shadow-[0_1px_2px_rgba(16,24,40,.05)]",
        className,
      )}
    >
      {(title || action) && (
        <div className="mb-[15px] flex items-center justify-between">
          {title && (
            <div className="text-[13.5px] font-bold tracking-tight text-slate-800">{title}</div>
          )}
          {action}
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-xs">
          <thead>
            <tr>
              {columns.map((c, i) => (
                <th
                  key={i}
                  className={cn(
                    "whitespace-nowrap border-b border-slate-200 pb-[9px] pr-[10px] text-left text-[10.5px] font-bold uppercase tracking-[.04em] text-slate-400",
                    c.className,
                  )}
                >
                  {c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.map((row, i) => (
              <tr
                key={i}
                className="[&>td]:border-b [&>td]:border-slate-100 [&>td]:py-[10px] [&>td]:pr-[10px] [&>td]:align-middle [&>td]:font-medium [&>td]:text-slate-600 hover:[&>td]:bg-slate-50 last:[&>td]:border-b-0"
              >
                {renderRow(row, i)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mt-[14px] flex items-center justify-between border-t border-slate-100 pt-[14px]">
        <span className="text-[11.5px] font-semibold text-slate-400">
          {visible.length} / {rows.length}
          {unit} 표시
        </span>
        {hasMore && (
          <button
            onClick={() => setCount((c) => Math.min(c + pageSize, rows.length))}
            className="rounded-full border border-slate-200 bg-slate-50 px-4 py-[7px] text-[11.5px] font-bold text-slate-600 transition hover:bg-slate-100"
          >
            더 보기
          </button>
        )}
      </div>
    </div>
  );
}
