import {
  seeded,
  pick,
  ri,
  studentId,
  studentName,
  genDate,
  NATIONS,
  DEPTS,
  PROFS,
  STAFF,
  TOPIK,
  type Rng,
} from "@/lib/seeded";
import type { StudentListRow, StudentProfile, StudentRisk, RiskReason } from "@/types/student";

const RISK_REASON_POOL: RiskReason[] = [
  { label: "출석 저조 (52%)", color: "var(--red)" },
  { label: "체류만료 20일 이내", color: "var(--orange)" },
  { label: "TOPIK 기준 미충족", color: "var(--amber-ink)" },
  { label: "학사경고 2회", color: "var(--red)" },
  { label: "한국법령교육 미이수", color: "var(--amber-ink)" },
  { label: "최근 60일 로그인 없음", color: "var(--slate-400)" },
  { label: "장기 미상담 (120일+)", color: "var(--slate-400)" },
];

function buildProfile(
  rng: Rng,
  base: { id: string; name: string; nation: string; dept: string; prof: string; staff: string; score: number },
): StudentProfile {
  const { score } = base;
  const topik = pick(rng, TOPIK);
  return {
    ...base,
    visa: "D-2",
    visaExp: "2027.0" + (1 + ((score % 9) % 6)) + ".15",
    visaHistory: [{ d: "2024.03.01", e: "D-2 최초 발급" }],
    counsel: score >= 70 ? [{ d: "2026.06.01", e: "학적 상담" }] : [],
    riskTrend: [
      Math.max(10, score - 40),
      Math.max(10, score - 30),
      Math.max(10, score - 20),
      Math.max(10, score - 10),
      Math.max(10, score - 4),
      score,
    ],
    topikGrade: "TOPIK " + topik,
    topikReq: "TOPIK 3급 이상",
    topikDate: "2025.11.20",
    laweduStatus: score >= 60 ? "미이수" : "이수완료",
    laweduDate: "2026.05.10",
    docs: [],
    alerts: score >= 70 ? [{ d: "2026.06.20 09:00", t: "위험군 안내 알림" }] : [],
  };
}

type GeneratedData = {
  rows: StudentListRow[];
  profiles: Record<string, StudentProfile>;
  risk: Record<string, StudentRisk>;
};

/** 전체 학생 명단 60명 (샘플, seed 1212) + on-the-fly profiles & risk. */
function generate(): GeneratedData {
  const rng = seeded(1212);
  const rows: StudentListRow[] = [];
  const profiles: Record<string, StudentProfile> = {};
  const risk: Record<string, StudentRisk> = {};

  for (let i = 0; i < 60; i++) {
    const id = studentId(rng, i);
    const name = studentName(rng);
    const nation = pick(rng, NATIONS);
    const dept = pick(rng, DEPTS);
    const prof = pick(rng, PROFS);
    const staff = pick(rng, STAFF);
    const lastCounsel = rng() < 0.15 ? "상담 이력 없음" : genDate(rng, 3, 6);
    const lastLogin = genDate(rng, 5, 6);
    const score = ri(rng, 28, 98);
    const riskTone = score >= 70 ? "high" : score >= 40 ? "mid" : "low";

    const reasonCount = score >= 70 ? 3 : score >= 40 ? 2 : 1;
    const reasons = [...RISK_REASON_POOL].sort(() => rng() - 0.5).slice(0, reasonCount);

    rows.push({ id, name, nation, dept, prof, staff, lastCounsel, lastLogin, score, riskTone });
    risk[id] = { id, name, score, reasons };
    profiles[id] = buildProfile(rng, { id, name, nation, dept, prof, staff, score });
  }

  return { rows, profiles, risk };
}

const DATA = generate();

export const STUDENT_LIST = DATA.rows;
export const GENERATED_PROFILES = DATA.profiles;
export const GENERATED_RISK = DATA.risk;
