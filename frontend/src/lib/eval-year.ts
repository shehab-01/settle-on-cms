/**
 * The 평가연도 chosen on the screen (WO-Y1). Kept per browser tab, so two tabs can show two years, and a new tab starts
 * on the school's current year. `null` = the current year. Every API call sends the choice (`axiosInstance`), and the
 * server then reads and writes only that year.
 */
const KEY = "settleon-eval-year";

export const YEAR_HEADER = "X-Eval-Year";

export function chosenYear(): number | null {
  if (typeof window === "undefined") return null;
  const year = Number(window.sessionStorage.getItem(KEY));
  return Number.isInteger(year) && year > 0 ? year : null;
}

export function clearChosenYear(): void {
  if (typeof window !== "undefined") window.sessionStorage.removeItem(KEY);
}

/** Open another year (null: back to the current one), on this page or on ``path``. Loads the page anew, so nothing of the
 * old year stays on it. */
export function openYear(year: number | null, path?: string): void {
  if (year === null) clearChosenYear();
  else window.sessionStorage.setItem(KEY, String(year));
  if (path && path !== window.location.pathname) window.location.assign(path);
  else window.location.reload();
}

/** 2025 → "25", as the forms write "25년도 2학기" */
export const y2 = (year: number) => String(year % 100).padStart(2, "0");
/** 2025 → "'25" */
export const yy = (year: number) => `'${y2(year)}`;

/** The 기준일 options in words, for a 평가연도 (the dates themselves are in the year's rules). */
export function basisTexts(year: number) {
  const [last, now] = [yy(year - 1), yy(year)];
  const february = new Date(year, 2, 0).getDate();
  return {
    tuition: { option1: `${last} 2학기 10.1. / ${now} 1학기 4.1.`, option2: `${last} 2학기 12.31. / ${now} 1학기 6.30.` },
    law: {
      option1: { day: `${last}.4.1`, period: `${last}.3.1~${now}.2.${february}` },
      option2: { day: `${now}.4.1`, period: `${now}.3.1~${now}.8.31` },
    },
    dropout: `${year - 1}.3.1. ~ ${year}.2.${february}.`,
  };
}
