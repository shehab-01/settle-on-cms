import { USE_MOCK, mock, axiosInstance } from "@/lib/api/client";
import { RISK_TOP5, STUDENT_PROFILES } from "@/data/students";
import { STUDENT_LIST, GENERATED_PROFILES, GENERATED_RISK } from "@/data/students-list";
import type {
  RiskStudent,
  StudentProfile,
  StudentSearchHit,
  StudentRisk,
  StudentListRow,
} from "@/types/student";

/** named-five risk keyed by id (for the risk-score modal) */
const NAMED_RISK: Record<string, StudentRisk> = Object.fromEntries(
  RISK_TOP5.map((s) => [s.id, { id: s.id, name: s.name, score: s.score, reasons: s.reasons }]),
);

/** every profile we know about: named five + the 60 generated */
const ALL_PROFILES: Record<string, StudentProfile> = { ...GENERATED_PROFILES, ...STUDENT_PROFILES };

export async function getRiskTop5(): Promise<RiskStudent[]> {
  if (USE_MOCK) return mock(RISK_TOP5);
  return axiosInstance.get<RiskStudent[]>("/students/risk/top5").then((r) => r.data);
}

export async function getStudentList(): Promise<StudentListRow[]> {
  if (USE_MOCK) return mock(STUDENT_LIST);
  return axiosInstance.get<StudentListRow[]>("/students").then((r) => r.data);
}

export async function getStudentProfile(id: string): Promise<StudentProfile | null> {
  if (USE_MOCK) return mock(ALL_PROFILES[id] ?? null);
  return axiosInstance.get<StudentProfile>(`/students/${id}`).then((r) => r.data);
}

export async function getStudentRisk(id: string): Promise<StudentRisk | null> {
  if (USE_MOCK) return mock(NAMED_RISK[id] ?? GENERATED_RISK[id] ?? null);
  return axiosInstance.get<StudentRisk>(`/students/${id}/risk`).then((r) => r.data);
}

export async function searchStudents(query: string): Promise<StudentSearchHit[]> {
  const q = query.trim();
  if (!q) return [];

  if (USE_MOCK) {
    const qLower = q.toLowerCase();
    const hits = Object.values(ALL_PROFILES)
      .filter(
        (p) =>
          p.name.toLowerCase().includes(qLower) ||
          p.id.includes(q) ||
          p.nation.includes(q) ||
          p.visa.toLowerCase().includes(qLower),
      )
      .slice(0, 8)
      .map<StudentSearchHit>((p) => ({
        id: p.id,
        name: p.name,
        nation: p.nation,
        visa: p.visa,
        score: p.score,
      }));
    return mock(hits, 60);
  }

  return axiosInstance
    .get<StudentSearchHit[]>("/students/search", { params: { q } })
    .then((r) => r.data);
}
