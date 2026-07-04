export type RiskReason = { label: string; color: string };

export type RiskStudent = {
  id: string;
  name: string;
  nation: string;
  score: number;
  reasons: RiskReason[];
};

export type VisaEvent = { d: string; e: string };
export type CounselEntry = { d: string; e: string };
export type AlertEntry = { d: string; t: string };
export type StudentDoc = { n: string; s: string };

export type StudentProfile = {
  id: string;
  name: string;
  nation: string;
  dept: string;
  prof: string;
  staff: string;
  score: number;
  visa: string;
  visaExp: string;
  visaHistory: VisaEvent[];
  counsel: CounselEntry[];
  riskTrend: number[];
  topikGrade: string;
  topikReq: string;
  topikDate: string;
  laweduStatus: "이수완료" | "미이수";
  laweduDate: string;
  docs: StudentDoc[];
  alerts: AlertEntry[];
};

/** A search-result shape the global search dropdown consumes. */
export type StudentSearchHit = {
  id: string;
  name: string;
  nation: string;
  visa: string;
  score: number;
};

/** Risk-score modal payload (student + contributing factors). */
export type StudentRisk = {
  id: string;
  name: string;
  score: number;
  reasons: RiskReason[];
};

/** A row in the 전체 학생 명단 table. */
export type StudentListRow = {
  id: string;
  name: string;
  nation: string;
  dept: string;
  prof: string;
  staff: string;
  lastCounsel: string;
  lastLogin: string;
  score: number;
  riskTone: "high" | "mid" | "low";
};

export type Notification = {
  id: string;
  text: string;
  time: string;
  /** tailwind-safe css color var, e.g. "var(--c-warning)" */
  dot: string;
  href: string;
};
