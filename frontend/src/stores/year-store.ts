import { create } from "zustand";

import { getYears, type YearInfo } from "@/lib/api/tenant";
import { chosenYear, clearChosenYear, openYear } from "@/lib/eval-year";

type YearState = {
  /** the school's current 평가연도; null until loaded */
  current: number | null;
  /** the year on the screen (the chosen one, else the current one); null until loaded, as the server draws the page
   * without knowing the choice */
  year: number | null;
  years: YearInfo[];
  load: () => Promise<void>;
};

export const useYearStore = create<YearState>((set) => ({
  current: null,
  year: null,
  years: [],
  load: async () => {
    const { current, years } = await getYears();
    const chosen = chosenYear();
    if (chosen !== null && !years.some((y) => y.year === chosen && y.state === "input")) {
      if (chosen !== current) return openYear(null); // gone (another school or a changed current year): start over
      clearChosenYear();
    }
    set({ current, years, year: chosen ?? current });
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

/** The screen shows another year than the school's current one. */
export function usePastYear(): number | null {
  return useYearStore((s) => (s.current !== null && s.year !== s.current ? s.year : null));
}
