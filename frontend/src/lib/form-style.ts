import type * as React from "react";

import data from "@/data/form-style.json";

/** A sheet of the 재단's workbook; each has its own heading colours (WO-34, 4). */
export type FormKey = keyof typeof data.colors;
/** A 세부현황 table of the forms. */
export type ListKey = keyof typeof data.lists;

/** One title band of a 세부현황 table and the headings under it, each as the lines of its cell. */
export type ListBand = { title: string; columns: string[][] };

export const listBands = (key: ListKey): ListBand[] => data.lists[key];

/** The colours of a form, for the parts inside it: `bg-(--form-head)`, `bg-(--form-second)`, `bg-(--form-list)`. */
export function formVars(form: FormKey): React.CSSProperties {
  const c = data.colors[form];
  return { "--form-head": c.head, "--form-second": c.second, "--form-list": c.list } as React.CSSProperties;
}
