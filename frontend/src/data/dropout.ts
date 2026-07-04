import { seeded, pick, ri, studentId, studentName, NATIONS, DEPTS } from "@/lib/seeded";
import type { PillTone } from "@/components/common/pill";

const DROP_REASON = ["자퇴", "제적(미등록)", "제적(학사경고누적)", "전과·이적"] as const;

export type DropoutRow = {
  id: string;
  name: string;
  nation: string;
  dept: string;
  date: string;
  reason: string;
  tone: PillTone;
};

/** 중도탈락 학생 44명 (seed 2002). */
export function generateDropoutList(): DropoutRow[] {
  const rng = seeded(2002);
  const rows: DropoutRow[] = [];
  for (let i = 0; i < 44; i++) {
    const id = studentId(rng, i);
    const name = studentName(rng);
    const nation = pick(rng, NATIONS);
    const dept = pick(rng, DEPTS);
    const date = "2026.0" + ri(rng, 1, 2) + "." + String(ri(rng, 1, 28)).padStart(2, "0");
    const reason = pick(rng, DROP_REASON);
    const tone: PillTone = reason.includes("자퇴")
      ? "slate"
      : reason.includes("제적")
        ? "orange"
        : "blue";
    rows.push({ id, name, nation, dept, date, reason, tone });
  }
  return rows;
}

export type DropoutRiskRow = {
  id: string;
  name: string;
  attendance: number;
  warnings: number;
  level: string;
  tone: PillTone;
};

/** 중도탈락 위험예측 37명 = 고위험7 + 중위험12 + 관찰필요18 (seed 3003). */
export function generateDropoutRiskList(): DropoutRiskRow[] {
  const rng = seeded(3003);
  const rows: DropoutRiskRow[] = [];
  for (let i = 0; i < 37; i++) {
    const id = studentId(rng, i);
    const name = studentName(rng);
    let level: string, tone: PillTone, attRange: [number, number], warnRange: [number, number];
    if (i < 7) {
      level = "고위험"; tone = "red"; attRange = [40, 59]; warnRange = [2, 3];
    } else if (i < 19) {
      level = "중위험"; tone = "amber"; attRange = [60, 74]; warnRange = [1, 2];
    } else {
      level = "관찰필요"; tone = "orange"; attRange = [75, 84]; warnRange = [0, 1];
    }
    const attendance = ri(rng, attRange[0], attRange[1]);
    const warnings = ri(rng, warnRange[0], warnRange[1]);
    rows.push({ id, name, attendance, warnings, level, tone });
  }
  return rows;
}

/** 연도별 중도탈락률 추이. */
export const DROPOUT_TREND = [
  { label: "2022", value: 8.1 },
  { label: "2023", value: 7.4 },
  { label: "2024", value: 6.8 },
  { label: "2025", value: 6.0 },
  { label: "2026", value: 5.2 },
];
