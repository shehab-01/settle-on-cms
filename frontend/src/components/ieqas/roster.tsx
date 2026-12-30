"use client";

import * as React from "react";

import { formVars, listBands, type FormKey, type ListKey } from "@/lib/form-style";
import { cn } from "@/lib/utils";
import { useYear } from "@/stores/year-store";

import { downloadCsv, withYear } from "./format";
import { FormGuide } from "./form-guide";
import { HelpTip, type HelpKey } from "./help-tip";

export type RosterColumn<R> = {
  /** only for SettleOn's own columns: the form's columns get their headings from the form, in its order */
  label?: string;
  render: (row: R, index: number) => React.ReactNode;
  /** the text written to the downloaded file (defaults to the rendered value when it is text) */
  csv?: (row: R, index: number) => string | number | null | undefined;
  /** a value the school enters or checks (the form's yellow cell) */
  input?: boolean;
  align?: "left" | "right";
  /** SettleOn's own column (반영 여부, 사유): shown, but left out of the downloaded form file */
  screenOnly?: boolean;
  /** a longer text: in lines of its own column instead of one long line */
  wrap?: boolean;
  /** a remark most rows do not have (비고, 사유): left empty rather than shown as "—" */
  remark?: boolean;
  /** the form's own explanation of the column, opened from the header (WO-V7) */
  help?: HelpKey;
};

/** The line around the form's own columns and between its title bands. */
const EDGE = "#6f87a8";

/** A blank cell shows as "—" (WO-H1), so a value that was never entered is visible; the downloaded file keeps it blank. */
function shown<R>(column: RosterColumn<R>, row: R, index: number): React.ReactNode {
  const value = column.render(row, index);
  const blank = value === "" || value === null || value === undefined;
  return blank && !column.remark && !column.screenOnly ? "—" : value;
}

/**
 * 세부현황 명단 as the form has it (WO-34, 4): title bands and numbered headings in the form's colour, a blue line around
 * its columns, and SettleOn's own columns apart from them. The form's columns, row by row, with "명단 내려받기" (CSV for pasting into the form).
 * Rows that are out of the calculation can be dimmed with ``muted``.
 */
export function RosterTable<R>({
  form,
  list,
  guide,
  caution,
  title,
  columns,
  rows,
  filename,
  muted,
  empty = "명단이 없습니다.",
  actions,
  footnote,
}: {
  form: FormKey;
  list: ListKey;
  /** the form's texts for "산식, 작성방법 및 유의사항" under the table */
  guide: HelpKey[];
  /** the form's rule on how the list is written, over the table */
  caution?: React.ReactNode;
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
  const bands = listBands(list);
  const heads = bands.flatMap((b) => b.columns);
  const formColumns = columns.filter((c) => !c.screenOnly);
  const own = columns.filter((c) => c.screenOnly);
  const headText = (i: number) => heads[i].join(" ");
  // the first column of each band, and the last of the form's
  const starts = new Set(bands.map((_, b) => bands.slice(0, b).reduce((n, x) => n + x.columns.length, 0)));
  const edge = (i: number): React.CSSProperties => ({
    ...(starts.has(i) && { borderLeft: `2px solid ${EDGE}` }),
    ...(i === formColumns.length - 1 && { borderRight: `2px solid ${EDGE}` }),
  });
  const top: React.CSSProperties = { borderTop: `2px solid ${EDGE}` };
  const cell = "border-b border-r border-slate-200";

  function download() {
    downloadCsv(
      withYear(filename, year),
      formColumns.map((_, i) => headText(i)),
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
    <div style={formVars(form)} className="rounded-xl border border-slate-200 bg-white p-4">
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
      {caution && (
        <div className="mb-2 rounded-md border border-amber/40 bg-amber-lt px-3 py-2 text-[11.5px] font-medium leading-[1.6] text-slate-700">
          {caution}
        </div>
      )}
      {rows.length === 0 ? (
        <div className="rounded-md border border-dashed border-slate-200 py-6 text-center text-[11.5px] font-semibold text-slate-400">
          {empty}
        </div>
      ) : (
        <div className="max-h-[460px] overflow-auto">
          {/* separate borders: collapsed ones do not stay with a heading that is held in place */}
          <table className="w-full min-w-max border-separate border-spacing-0 text-[11px]">
            <thead className="sticky top-0 z-10 text-slate-800">
              <tr>
                {bands.map((b, i) => (
                  <th
                    key={b.title}
                    scope="colgroup"
                    colSpan={b.columns.length}
                    style={{ ...top, borderLeft: `2px solid ${EDGE}`, ...(i === bands.length - 1 && { borderRight: `2px solid ${EDGE}` }) }}
                    className={cn(cell, "bg-(--form-list) px-2 py-[7px] text-center text-[12.5px] font-bold")}
                  >
                    {b.title}
                  </th>
                ))}
                {own.length > 0 && (
                  <th
                    scope="colgroup"
                    colSpan={own.length}
                    className={cn(cell, "border-t bg-[#e9eafc] px-2 py-[7px] text-center text-[12.5px] font-bold")}
                  >
                    SettleOn 확인
                  </th>
                )}
              </tr>
              <tr>
                {formColumns.map((c, i) => (
                  <th key={i} scope="col" style={edge(i)} className={cn(cell, "whitespace-nowrap bg-(--form-list) px-2 py-[6px] text-center font-bold")}>
                    <HelpTip k={c.help} className="text-center">
                      {heads[i].map((line) => (
                        <span key={line} className="block">
                          {line}
                        </span>
                      ))}
                    </HelpTip>
                  </th>
                ))}
                {own.map((c) => (
                  <th key={c.label} scope="col" className={cn(cell, "whitespace-nowrap bg-[#e9eafc] px-2 py-[6px] text-center font-bold")}>
                    {c.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i} className={cn("align-top", muted?.(r) && "text-slate-400")}>
                  {[...formColumns, ...own].map((c, j) => (
                    <td
                      key={j}
                      style={{ ...edge(j), ...(i === rows.length - 1 && !c.screenOnly && { borderBottom: `2px solid ${EDGE}` }) }}
                      className={cn(
                        cell,
                        "whitespace-nowrap px-2 py-[5px] font-medium",
                        c.align === "right" && "text-right tabular-nums",
                        c.input && "bg-amber-lt/60",
                        !muted?.(r) && "text-slate-700",
                      )}
                    >
                      {c.wrap ? <div className="min-w-[150px] max-w-[280px] whitespace-normal break-keep">{shown(c, r, i)}</div> : shown(c, r, i)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="mt-2 text-[11px] font-medium leading-[1.6] text-slate-500">
        {rows.length > 0 && (
          <p>
            파란 테두리 안이 공식 서식의 {formColumns.length}개 열이고, 오른쪽 연보라 두 열은 SettleOn이 더하는 확인용 열입니다. 노랑 칸은 대학이
            입력하는 칸입니다.
          </p>
        )}
        {footnote && <p>{footnote}</p>}
      </div>
      <FormGuide guide={guide} columns={formColumns.flatMap((c, i) => (c.help ? [{ label: headText(i), k: c.help }] : []))} />
    </div>
  );
}
