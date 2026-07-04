import type { RiskStudent, StudentProfile } from "@/types/student";

/**
 * The five hand-authored students from the original HTML. These power the
 * home "위험학생 TOP 5" cards, the profile drawer, and global search.
 *
 * Larger generated lists (명단 tables) live with their own screens and use
 * the seeded generators in `lib/seeded.ts`.
 */

export const RISK_TOP5: RiskStudent[] = [
  {
    id: "20221045",
    name: "Pham T.",
    nation: "베트남",
    score: 96,
    reasons: [
      { label: "체류만료 2일", color: "var(--red)" },
      { label: "불법체류 확정", color: "var(--red)" },
    ],
  },
  {
    id: "20231087",
    name: "Tran M.",
    nation: "베트남",
    score: 92,
    reasons: [
      { label: "출석저조 52%", color: "var(--red)" },
      { label: "학사경고 2회", color: "var(--red)" },
    ],
  },
  {
    id: "20241102",
    name: "Zhang W.",
    nation: "중국",
    score: 81,
    reasons: [
      { label: "체류만료 46일", color: "var(--orange)" },
      { label: "TOPIK 미충족", color: "var(--amber-ink)" },
    ],
  },
  {
    id: "20231210",
    name: "Li Y.",
    nation: "중국",
    score: 77,
    reasons: [
      { label: "체류만료 63일", color: "var(--orange)" },
      { label: "출입국 예약 미완료", color: "var(--amber-ink)" },
    ],
  },
  {
    id: "20251203",
    name: "Sato K.",
    nation: "일본",
    score: 68,
    reasons: [
      { label: "TOPIK 미충족", color: "var(--amber-ink)" },
      { label: "장기 미상담", color: "var(--slate-400)" },
    ],
  },
];

export const STUDENT_PROFILES: Record<string, StudentProfile> = {
  "20221045": {
    id: "20221045", name: "Pham T.", nation: "베트남", dept: "호텔경영학과",
    prof: "박서연 교수", staff: "국제처 김담당", score: 96,
    visa: "D-2", visaExp: "2026.07.02",
    visaHistory: [
      { d: "2024.03.01", e: "D-2 최초 발급" },
      { d: "2025.03.01", e: "D-2 체류기간 연장" },
    ],
    counsel: [
      { d: "2025.12.10", e: "학적 상담 — 자퇴 의사 확인" },
      { d: "2025.06.02", e: "비자 상담" },
    ],
    riskTrend: [42, 55, 61, 74, 88, 96],
    topikGrade: "2급", topikReq: "TOPIK 2급 이상", topikDate: "2025.11.20",
    laweduStatus: "이수완료", laweduDate: "2025.05.10",
    docs: [{ n: "불법체류 확인 공문", s: "제출완료" }],
    alerts: [{ d: "2026.06.25 09:00", t: "체류만료 60일 이내 안내" }],
  },
  "20231087": {
    id: "20231087", name: "Tran M.", nation: "베트남", dept: "호텔경영학과",
    prof: "이정훈 교수", staff: "국제처 이담당", score: 92,
    visa: "D-2", visaExp: "2027.01.20",
    visaHistory: [{ d: "2023.03.01", e: "D-2 최초 발급" }],
    counsel: [
      { d: "2026.06.20", e: "학적 상담" },
      { d: "2026.03.15", e: "출석 관련 상담" },
    ],
    riskTrend: [38, 44, 53, 67, 80, 92],
    topikGrade: "3급", topikReq: "TOPIK 2급 이상", topikDate: "2025.07.18",
    laweduStatus: "미이수", laweduDate: "2026.05.10",
    docs: [],
    alerts: [{ d: "2026.06.18 11:00", t: "중도탈락 예방 상담 안내" }],
  },
  "20241102": {
    id: "20241102", name: "Zhang W.", nation: "중국", dept: "컴퓨터공학과",
    prof: "김도윤 교수", staff: "국제처 박담당", score: 81,
    visa: "D-2", visaExp: "2026.08.15",
    visaHistory: [{ d: "2024.09.01", e: "D-2 최초 발급" }],
    counsel: [{ d: "2025.10.02", e: "비자 상담" }],
    riskTrend: [30, 35, 48, 60, 72, 81],
    topikGrade: "2급", topikReq: "TOPIK 3급 이상", topikDate: "2025.10.20",
    laweduStatus: "이수완료", laweduDate: "2025.06.01",
    docs: [],
    alerts: [{ d: "2026.06.25 09:00", t: "체류만료 60일 이내 안내" }],
  },
  "20231210": {
    id: "20231210", name: "Li Y.", nation: "중국", dept: "전자공학과",
    prof: "최은서 교수", staff: "국제처 최담당", score: 77,
    visa: "D-2", visaExp: "2026.09.01",
    visaHistory: [
      { d: "2023.09.01", e: "D-2 최초 발급" },
      { d: "2025.09.01", e: "D-2 체류기간 연장" },
    ],
    counsel: [],
    riskTrend: [25, 33, 41, 55, 66, 77],
    topikGrade: "3급", topikReq: "TOPIK 3급 이상", topikDate: "2025.11.20",
    laweduStatus: "이수완료", laweduDate: "2025.05.20",
    docs: [],
    alerts: [{ d: "2026.06.10 09:00", t: "출입국 예약 안내" }],
  },
  "20251203": {
    id: "20251203", name: "Sato K.", nation: "일본", dept: "디자인학과",
    prof: "정민재 교수", staff: "국제처 이담당", score: 68,
    visa: "D-2", visaExp: "2027.04.01",
    visaHistory: [{ d: "2025.03.01", e: "D-2 최초 발급" }],
    counsel: [{ d: "2025.09.05", e: "학업 상담" }],
    riskTrend: [20, 28, 35, 48, 58, 68],
    topikGrade: "2급", topikReq: "TOPIK 3급 이상", topikDate: "2025.09.10",
    laweduStatus: "미이수", laweduDate: "2026.05.10",
    docs: [],
    alerts: [{ d: "2026.06.10 09:00", t: "TOPIK 취득 촉구 안내" }],
  },
};
