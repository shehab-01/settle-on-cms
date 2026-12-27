"use client";

import * as React from "react";

import { cn } from "@/lib/utils";

import { useYear } from "@/stores/year-store";

import { downloadCsv, withYear } from "./format";
import { HelpTip, type HelpKey } from "./help-tip";

export type RosterColumn<R> = {
  label: string;
  render: (row: R, index: number) => React.ReactNode;
  /** the text written to the downloaded file (defaults to the rendered value when it is text) */
  csv?: (row: R, index: number) => string | number | null | undefined;
  /** a value the school enters or checks (the form's yellow cell) */
  input?: boolean;
  align?: "left" | "right";
  /** SettleOn's own column (반영 여부, 사유): shown, but left out of the downloaded form file */
  screenOnly?: boolean;
  /** a remark most rows do not have (비고, 사유): left empty rather than shown as "—" */
  remark?: boolean;
  /** the form's own explanation of the column, opened from the header (WO-V7) */
  help?: HelpKey;
};

/** A blank cell shows as "—" (WO-H1), so a value that was never entered is visible; the downloaded file keeps it blank. */
function shown<R>(column: RosterColumn<R>, row: R, index: number): React.ReactNode {
  const value = column.render(row, index);
  const blank = value === "" || value === null || value === undefined;
  return blank && !column.remark && !column.screenOnly ? "—" : value;
}

/**
 * 세부현황 명단: the form's columns, row by row, with "명단 내려받기" (CSV for pasting into the form).
 * Rows that are out of the calculation can be dimmed with ``muted``.
 */
export function RosterTable<R>({
  title,
  columns,
  rows,
  filename,
  muted,
  empty = "명단이 없습니다.",
  actions,
  footnote,
}: {
  title: React.ReactNode;
  columns: RosterColumn<R>[];
  rows: R[];
  filename: string;
  muted?: (row: R) => boolean;
  empty?: string;
  actions?: React.ReactNode;
  footnote?: React.ReactNode;
}) {
  const year = useYear();
  function download() {
    const formColumns = columns.filter((c) => !c.screenOnly);
    downloadCsv(
      withYear(filename, year),
      formColumns.map((c) => c.label),
      rows.map((r, i) =>
        formColumns.map((c) => {
          if (c.csv) return c.csv(r, i);
          const v = c.render(r, i);
          return typeof v === "string" || typeof v === "number" ? v : "";
        }),
      ),
    );
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <span className="text-[13.5px] font-bold text-slate-800">{title}</span>
        <div className="flex items-center gap-2">
          {actions}
          <button
            type="button"
            onClick={download}
            disabled={rows.length === 0}
            className="rounded-md border border-slate-200 px-2.5 py-1 text-[11px] font-bold text-slate-600 hover:border-blue-md hover:text-blue disabled:opacity-40"
          >
            명단 내려받기
          </button>
        </div>
      </div>
      <div className="mb-2 flex items-center gap-1.5 text-[10.5px] font-semibold text-slate-400">
        <span className="inline-block size-3 rounded-sm border border-amber/50 bg-amber-lt" /> 노란 칸 = 대학이
        입력·검토하는 값 (재단 양식과 같은 규칙)
      </div>
      {rows.length === 0 ? (
        <div className="rounded-md border border-dashed border-slate-200 py-6 text-center text-[11.5px] font-semibold text-slate-400">
          {empty}
        </div>
      ) : (
        <div className="max-h-[460px] overflow-auto rounded-md border border-slate-100">
          <table className="w-full min-w-max border-collapse text-[11px]">
            <thead className="sticky top-0 z-10 bg-slate-50 text-slate-500">
              <tr>
                {columns.map((c) => (
                  <th
                    key={c.label}
                    className={cn(
                      "whitespace-nowrap px-2 py-[6px] text-left font-bold",
                      c.screenOnly && "bg-blue-lt/60 text-blue",
                    )}
                  >
                    <HelpTip k={c.help}>{c.label}</HelpTip>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i} className={cn("border-t border-slate-100 align-top", muted?.(r) && "text-slate-400")}>
                  {columns.map((c) => (
                    <td
                      key={c.label}
                      className={cn(
                        "whitespace-nowrap px-2 py-[5px] font-medium",
                        c.align === "right" && "text-right tabular-nums",
                        c.input && "bg-amber-lt/60",
                        !muted?.(r) && "text-slate-700",
                      )}
                    >
                      {shown(c, r, i)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {footnote && <div className="mt-2 text-[11px] font-medium leading-[1.6] text-slate-500">{footnote}</div>}
    </div>
  );
}
