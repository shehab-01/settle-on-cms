import { seeded, pick, ri, studentId, studentName, NATIONS } from "@/lib/seeded";
import type { PillTone } from "@/components/common/pill";

export type IllegalRiskRow = {
  id: string;
  name: string;
  nation: string;
  visa: string;
  expDate: string;
  expDateDanger: boolean;
  status: { label: string; tone: PillTone };
};

/**
 * 불법체류 위험군 23명 = 5명 불법체류확정 + 18명 체류만료임박.
 * Ported from the HTML makeListRenderer('wrap-ill-risk', 23, …, seed 1001).
 * Call order preserved so output matches the original deterministically.
 */
export function generateIllegalRiskList(): IllegalRiskRow[] {
  const rng = seeded(1001);
  const rows: IllegalRiskRow[] = [];
  for (let i = 0; i < 23; i++) {
    const id = studentId(rng, i);
    const name = studentName(rng);
    const nation = pick(rng, NATIONS);
    const visa = "D-2";
    if (i < 5) {
      const date = "2026.0" + ri(rng, 6, 7) + "." + String(ri(rng, 1, 28)).padStart(2, "0");
      rows.push({
        id, name, nation, visa,
        expDate: date, expDateDanger: true,
        status: { label: "불법체류확정", tone: "red" },
      });
    } else {
      const dday = ri(rng, 3, 59);
      const date = "2026.08." + String(ri(rng, 1, 28)).padStart(2, "0");
      rows.push({
        id, name, nation, visa,
        expDate: date, expDateDanger: false,
        status: { label: `체류만료임박(${dday}일)`, tone: "amber" },
      });
    }
  }
  return rows;
}
