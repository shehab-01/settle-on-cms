/**
 * 불법체류율 Rule Engine — ported 1:1 from the HTML simulator.
 * Pure logic (no DOM), so it can back the interactive simulator now and a
 * real endpoint later without change.
 */

export type CertStatus = "CERTIFIED" | "NOT_CERTIFIED";
export type SchoolType = "4YEAR" | "COLLEGE" | "GRAD_SCHOOL";
type Judge = "COUNT" | "RATIO";
type Cmp = "LT" | "LTE" | "GT" | "GTE";

type ThresholdRow = {
  cert: CertStatus;
  school: SchoolType;
  min: number;
  max: number | null;
  judge: Judge;
  cmp: Cmp;
  val: number;
};

export const THRESHOLD_TABLE: ThresholdRow[] = [
  { cert: "CERTIFIED", school: "4YEAR", min: 0, max: 50, judge: "COUNT", cmp: "LTE", val: 1 },
  { cert: "CERTIFIED", school: "4YEAR", min: 50, max: 100, judge: "COUNT", cmp: "LTE", val: 2 },
  { cert: "CERTIFIED", school: "4YEAR", min: 100, max: 150, judge: "COUNT", cmp: "LTE", val: 3 },
  { cert: "CERTIFIED", school: "4YEAR", min: 150, max: 1000, judge: "RATIO", cmp: "LT", val: 2 },
  { cert: "CERTIFIED", school: "4YEAR", min: 1000, max: null, judge: "RATIO", cmp: "LT", val: 1 },
  { cert: "CERTIFIED", school: "COLLEGE", min: 0, max: 30, judge: "COUNT", cmp: "LTE", val: 1 },
  { cert: "CERTIFIED", school: "COLLEGE", min: 30, max: 100, judge: "COUNT", cmp: "LTE", val: 2 },
  { cert: "CERTIFIED", school: "COLLEGE", min: 100, max: 150, judge: "COUNT", cmp: "LTE", val: 3 },
  { cert: "CERTIFIED", school: "COLLEGE", min: 150, max: 1000, judge: "RATIO", cmp: "LT", val: 2 },
  { cert: "CERTIFIED", school: "COLLEGE", min: 1000, max: null, judge: "RATIO", cmp: "LT", val: 1 },
  { cert: "CERTIFIED", school: "GRAD_SCHOOL", min: 0, max: 50, judge: "COUNT", cmp: "LTE", val: 1 },
  { cert: "CERTIFIED", school: "GRAD_SCHOOL", min: 50, max: 100, judge: "COUNT", cmp: "LTE", val: 2 },
  { cert: "CERTIFIED", school: "GRAD_SCHOOL", min: 100, max: 150, judge: "COUNT", cmp: "LTE", val: 3 },
  { cert: "CERTIFIED", school: "GRAD_SCHOOL", min: 150, max: 1000, judge: "RATIO", cmp: "LT", val: 2 },
  { cert: "CERTIFIED", school: "GRAD_SCHOOL", min: 1000, max: null, judge: "RATIO", cmp: "LT", val: 1 },
  { cert: "NOT_CERTIFIED", school: "4YEAR", min: 0, max: 20, judge: "COUNT", cmp: "LT", val: 2 },
  { cert: "NOT_CERTIFIED", school: "4YEAR", min: 20, max: 30, judge: "COUNT", cmp: "LT", val: 3 },
  { cert: "NOT_CERTIFIED", school: "4YEAR", min: 30, max: null, judge: "RATIO", cmp: "LT", val: 5 },
  { cert: "NOT_CERTIFIED", school: "COLLEGE", min: 0, max: 20, judge: "COUNT", cmp: "LT", val: 2 },
  { cert: "NOT_CERTIFIED", school: "COLLEGE", min: 20, max: 30, judge: "COUNT", cmp: "LT", val: 3 },
  { cert: "NOT_CERTIFIED", school: "COLLEGE", min: 30, max: 300, judge: "RATIO", cmp: "LT", val: 8 },
  { cert: "NOT_CERTIFIED", school: "COLLEGE", min: 300, max: null, judge: "RATIO", cmp: "LT", val: 5 },
  { cert: "NOT_CERTIFIED", school: "GRAD_SCHOOL", min: 0, max: 20, judge: "COUNT", cmp: "LT", val: 2 },
  { cert: "NOT_CERTIFIED", school: "GRAD_SCHOOL", min: 20, max: 30, judge: "COUNT", cmp: "LT", val: 3 },
  { cert: "NOT_CERTIFIED", school: "GRAD_SCHOOL", min: 30, max: 300, judge: "RATIO", cmp: "LT", val: 8 },
  { cert: "NOT_CERTIFIED", school: "GRAD_SCHOOL", min: 300, max: null, judge: "RATIO", cmp: "LT", val: 5 },
];

function compareVal(v: number, cmp: Cmp, t: number): boolean {
  if (cmp === "LT") return v < t;
  if (cmp === "LTE") return v <= t;
  if (cmp === "GT") return v > t;
  return v >= t;
}

// INVESTIGATION_RISK bands — mirrors seeds/illegal_stay.py INVESTIGATION_RULES
// (실태조사 비율기준과 동일: 4YEAR ≥30명 → ≥5%; COLLEGE/GRAD 30~300 → ≥8%, ≥300 → ≥5%).
// Below the ratio bands (COUNT 구간) there is no ratio rule — a failing small
// school classifies as CERTIFICATION_RISK, never INVESTIGATION_RISK.
const INVESTIGATION_BANDS: {
  school: SchoolType;
  min: number;
  max: number | null;
  pct: number;
}[] = [
  { school: "4YEAR", min: 30, max: null, pct: 5 },
  { school: "COLLEGE", min: 30, max: 300, pct: 8 },
  { school: "COLLEGE", min: 300, max: null, pct: 5 },
  { school: "GRAD_SCHOOL", min: 30, max: 300, pct: 8 },
  { school: "GRAD_SCHOOL", min: 300, max: null, pct: 5 },
];

export type SimInput = {
  cert: CertStatus;
  school: SchoolType;
  count: number;
  illegal: number;
};

export type RiskLevel = "NORMAL" | "CERTIFICATION_RISK" | "INVESTIGATION_RISK";

export type SimResult =
  | { matched: false }
  | {
      matched: true;
      range: string;
      judge: string;
      threshold: string;
      value: string;
      passed: boolean;
      risk: RiskLevel;
    };

export function runSimulation({ cert, school, count, illegal }: SimInput): SimResult {
  const row = THRESHOLD_TABLE.find(
    (r) => r.cert === cert && r.school === school && count >= r.min && (r.max === null || count < r.max),
  );
  if (!row) return { matched: false };

  const value = row.judge === "COUNT" ? illegal : (illegal / count) * 100;
  const passed = compareVal(value, row.cmp, row.val);

  const ratioPct = (illegal / count) * 100;
  const band = INVESTIGATION_BANDS.find(
    (b) => b.school === school && count >= b.min && (b.max === null || count < b.max),
  );
  let risk: RiskLevel = "NORMAL";
  if (band && ratioPct >= band.pct) risk = "INVESTIGATION_RISK";
  else if (!passed) risk = "CERTIFICATION_RISK";

  return {
    matched: true,
    range: `${row.min}명 ~ ${row.max ? row.max + "명 미만" : "무제한"}`,
    judge: row.judge === "COUNT" ? "COUNT (절대인원)" : "RATIO (비율 %)",
    threshold: row.judge === "COUNT" ? `${row.val}명 이하` : `${row.val}% 미만`,
    value: row.judge === "COUNT" ? `${value}명` : `${value.toFixed(2)}%`,
    passed,
    risk,
  };
}
