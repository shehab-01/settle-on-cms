import * as React from "react";

import { SectionCard } from "@/components/common/section-card";

type SimpleTableProps = {
  columns: string[];
  rows: React.ReactNode[][];
  title?: React.ReactNode;
  /** wrap in a SectionCard (default true) */
  card?: boolean;
};

/** A small static table for fixed data (no pagination). Matches .tbl styling. */
export function SimpleTable({ columns, rows, title, card = true }: SimpleTableProps) {
  const table = (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-xs">
        <thead>
          <tr>
            {columns.map((c) => (
              <th
                key={c}
                className="whitespace-nowrap border-b border-slate-200 pb-[9px] pr-[10px] text-left text-[10.5px] font-bold uppercase tracking-[.04em] text-slate-400"
              >
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((cells, i) => (
            <tr
              key={i}
              className="[&>td]:border-b [&>td]:border-slate-100 [&>td]:py-[10px] [&>td]:pr-[10px] [&>td]:align-middle [&>td]:font-medium [&>td]:text-slate-600 last:[&>td]:border-b-0"
            >
              {cells.map((cell, j) => (
                <td key={j}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  if (!card) return table;
  return (
    <SectionCard title={title} className="mb-4">
      {table}
    </SectionCard>
  );
}
