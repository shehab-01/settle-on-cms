import { create } from "zustand";

import { getYears, type YearInfo, type Years } from "@/lib/api/tenant";
import { chosenYear, clearChosenYear, openYear } from "@/lib/eval-year";

type YearState = {
  /** the school's current 평가연도; null until loaded */
  current: number | null;
  /** the year on the screen (the chosen one, else the current one); null until loaded, as the server draws the page
   * without knowing the choice */
  year: number | null;
  years: YearInfo[];
  /** the year that can be started as a 초안 */
  next: Years["next"];
  load: () => Promise<void>;
};

export const useYearStore = create<YearState>((set) => ({
  current: null,
  year: null,
  years: [],
  next: null,
  load: async () => {
    const { current, years, next } = await getYears();
    const chosen = chosenYear();
    if (chosen !== null && !years.some((y) => y.year === chosen && (y.state === "input" || y.state === "draft"))) {
      if (chosen !== current) return openYear(null); // gone (another school or a changed current year): start over
      clearChosenYear();
    }
    set({ current, years, next, year: chosen ?? current });
  },
}));

const DEFAULT_YEAR = 2026;

/** The 평가연도 on the screen, for texts that name dates. */
export function useYear(): number {
  return useYearStore((s) => s.year) ?? DEFAULT_YEAR;
}

/** The 평가연도 on the screen when it is closed (read-only, WO-Y1), else null. */
export function useClosedYear(): number | null {
  return useYearStore((s) => (s.years.some((y) => y.year === s.year && y.closed) ? s.year : null));
}

const draftOf = (s: YearState) => (s.years.some((y) => y.year === s.year && y.state === "draft") ? s.year : null);

/** The 평가연도 on the screen when it is the 초안 of the next year (WO-Y7), else null. */
export function useDraftYear(): number | null {
  return useYearStore(draftOf);
}

/** The name of a downloaded file, with 초안 while the 초안 is on the screen (WO-Y8). */
export function draftMarked(filename: string): string {
  return draftOf(useYearStore.getState()) === null ? filename : filename.replace(/(\.[a-z]+)$/, "_초안$1");
}

/** The screen shows another year than the school's current one: an earlier one, or the 초안. */
export function useOtherYear(): number | null {
  return useYearStore((s) => (s.current !== null && s.year !== s.current ? s.year : null));
}
