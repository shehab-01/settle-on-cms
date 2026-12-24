"use client";

import * as React from "react";

import { useClosedYear } from "@/stores/year-store";

/** Everything typed or pressed inside is off while the 평가연도 on the screen is closed (WO-Y1). The server refuses the
 * change too; this only says so earlier. */
export function YearEditable({ children }: { children: React.ReactNode }) {
  const closed = useClosedYear() !== null;
  return (
    <fieldset disabled={closed} className="contents">
      {children}
    </fieldset>
  );
}
