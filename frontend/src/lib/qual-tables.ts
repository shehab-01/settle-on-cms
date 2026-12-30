/** 별첨1 표 입력 (WO-33, 2-1): what is typed, what is still empty and the 자동계산. The same as the server
 * (backend/ieqas/qualitative/tables.py), which decides. Numbers are text without commas. */

export type BudgetForm = {
  /** 선택 1 or 2 of the form; "" while none is chosen */
  basis: string;
  staff: string;
  students: string;
  office: string;
  total: string;
  /** 비목: the form's own three, then the added ones */
  items: { name: string; planned: string; spent: string }[];
};
export type ProgramForm = {
  basis: string;
  /** 기준 재학생수 of 선택 1 and 2 */
  enrolled: string[];
  /** 직전년도 2학기, 평가연도 1학기 */
  terms: { students: string; programs: { name: string; count: string }[] }[];
};
export type QualForm = BudgetForm | ProgramForm;
/** 단순 동영상 강의 수업 비율 제한 규정, the one of 종합 판정 */
export type VideoRule = { exists: boolean | null; text: string };

export const OWN_ITEMS = 3;
export const MAX_ROWS = 50;
/** rows of a term in the form */
const TERM_ROWS = 4;

export const isBudget = (form: QualForm): form is BudgetForm => "items" in form;

export const NO_ITEM = { name: "", planned: "", spent: "" };
export const NO_PROGRAM = { name: "", count: "" };

/** With the empty rows of the form to type in. */
export function withRows(form: QualForm): QualForm {
  if (isBudget(form)) return form;
  return {
    ...form,
    terms: form.terms.map((t) => ({
      ...t,
      programs: [...t.programs, ...Array.from({ length: Math.max(0, TERM_ROWS - t.programs.length) }, () => NO_PROGRAM)],
    })),
  };
}

/** What may stay of a typed or pasted number. */
export function numberText(text: string, decimals = 0): string {
  const [whole, ...rest] = text.normalize("NFKC").replace(/[^\d.]/g, "").split(".");
  const digits = whole.slice(0, 15);
  return decimals && rest.length ? `${digits}.${rest.join("").slice(0, decimals)}` : digits;
}

export function withCommas(number: string): string {
  const [whole, part] = number.split(".");
  return whole.replace(/\B(?=(\d{3})+$)/g, ",") + (part === undefined ? "" : `.${part}`);
}

const hundredths = (number: string) => {
  const [whole, part = ""] = number.split(".");
  return BigInt(whole + part.padEnd(2, "0"));
};

/** ``part`` ÷ ``of`` × 100 to two decimals, rounded as Excel does; null without both, or with 0 below. */
export function percent(part: string, of: string): string | null {
  if (!part || !of) return null;
  const [n, d] = [hundredths(part), hundredths(of)];
  if (d === BigInt(0)) return null;
  const digits = ((n * BigInt(20000) + d) / (BigInt(2) * d)).toString().padStart(3, "0");
  return `${withCommas(digits.slice(0, -2))}.${digits.slice(-2)}%`;
}

export function subtotal(term: ProgramForm["terms"][number]): { programs: number; takingPart: string } {
  const counts = term.programs.filter((p) => p.count).map((p) => BigInt(p.count));
  return {
    programs: term.programs.filter((p) => p.name.trim()).length,
    takingPart: counts.length ? counts.reduce((a, b) => a + b).toString() : "",
  };
}

/** How many places that must be filled are empty; a row without anything in it is not there. */
export function missingPlaces(form: QualForm, rule: VideoRule | null): number {
  const empty = (values: string[]) => values.filter((v) => !v.trim()).length;
  if (isBudget(form)) {
    const items = form.items.filter((r, i) => i < OWN_ITEMS || empty(Object.values(r)) < 3);
    return empty([form.basis, form.staff, form.students, form.office, form.total, ...items.flatMap((r) => Object.values(r))]);
  }
  const chosen = form.basis ? form.enrolled[Number(form.basis) - 1] : form.enrolled.join("");
  let n = empty([form.basis, chosen]);
  for (const term of form.terms) {
    const rows = term.programs.filter((p) => empty([p.name, p.count]) < 2);
    n += empty([term.students]) + (rows.length ? rows : [NO_PROGRAM]).reduce((sum, p) => sum + empty([p.name, p.count]), 0);
  }
  if (rule && (rule.exists === null || (rule.exists && !rule.text.trim()))) n += 1;
  return n;
}
