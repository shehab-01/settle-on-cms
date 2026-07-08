import { axiosInstance } from "@/lib/api/client";
import type {
  RiskStudent,
  StudentProfile,
  StudentSearchHit,
  StudentRisk,
  StudentListRow,
} from "@/types/student";

// LIVE: getStudentList, getStudentRisk, getRiskTop5, getStudentProfile, searchStudents.

/** LIVE — top 5 students by deterministic risk score. */
export async function getRiskTop5(): Promise<RiskStudent[]> {
  return axiosInstance.get<RiskStudent[]>("/students/risk/top5").then((r) => r.data);
}

/** LIVE — real roster + deterministic risk score. */
export async function getStudentList(): Promise<StudentListRow[]> {
  return axiosInstance.get<StudentListRow[]>("/students/list").then((r) => r.data);
}

/** LIVE — full profile aggregated from the roster + visa/topik/law/counseling. */
export async function getStudentProfile(id: string): Promise<StudentProfile | null> {
  return axiosInstance.get<StudentProfile>(`/students/${id}`).then((r) => r.data);
}

/** LIVE — real score + contributing reasons from the risk engine. */
export async function getStudentRisk(id: string): Promise<StudentRisk | null> {
  return axiosInstance.get<StudentRisk>(`/students/${id}/risk`).then((r) => r.data);
}

/** LIVE — global search by 이름 / 학번 / 국적. */
export async function searchStudents(query: string): Promise<StudentSearchHit[]> {
  const q = query.trim();
  if (!q) return [];
  return axiosInstance
    .get<StudentSearchHit[]>("/students/search", { params: { q } })
    .then((r) => r.data);
}

// --- Student detail page + single-student CRUD (P1) ------------------------

export type StudentBasic = {
  id: string; // 학번
  name: string;
  name_en: string | null;
  nationality: string | null;
  nationality_code: string | null;
  department: string | null;
  major: string | null;
  grade_year: number | null;
  degree_program: string | null; // UNDERGRAD | MASTERS | DOCTORAL
  academic_status: string; // ENROLLED | LEAVE | GRADUATED | EXPELLED
  admission_ym: string | null;
  visa_type: string | null;
  advisor_professor: string | null;
  staff_manager: string | null;
  email: string | null;
  phone: string | null;
  note: string | null;
};

export type StudentDetail = {
  basic: StudentBasic;
  score: number;
  riskReasons: { label: string; color: string }[];
  visa: {
    id: string; visa_type: string; expiry_date: string; issue_date: string;
    extension_status: string | null; extension_apply_date: string;
    appointment_at: string; appointment_reason: string; appointment_org: string;
  }[];
  illegal_stay: {
    id: string; confirmed: boolean; notified: boolean | null;
    confirmed_date: string; reason: string; source: string;
  }[];
  dropout: { id: string; dropout_date: string; dropout_type: string; reason: string }[];
  tuition: {
    id: string; registered: boolean; tuition_paid: number | null;
    scholarship: number | null; semester: string;
  }[];
  law_education: {
    id: string; completed: boolean; session_no: string;
    education_date: string; education_hours: number | null;
  }[];
  topik: {
    id: string; applicant_type: string; competency_type: string;
    topik_level: number | null; recognized_level: string; test_date: string; test_type: string;
  }[];
  attendance: { id: string; attendance_rate: number | null; semester: string }[];
  counsel: { id: string; counsel_date: string; counsel_type: string; counselor: string; memo: string }[];
};

export async function getStudentDetail(id: string): Promise<StudentDetail> {
  return axiosInstance.get<StudentDetail>(`/students/${id}/detail`).then((r) => r.data);
}

export async function createStudent(body: StudentBasic): Promise<StudentBasic> {
  return axiosInstance.post<StudentBasic>("/students", body).then((r) => r.data);
}

export async function updateStudent(
  id: string,
  body: Partial<Omit<StudentBasic, "id">>,
): Promise<StudentBasic> {
  return axiosInstance.patch<StudentBasic>(`/students/${id}`, body).then((r) => r.data);
}

/** P2 — upsert one student's single record for a domain (recalcs the indicator). */
export type StudentRecordDomain =
  | "visa" | "illegal-stay" | "dropout" | "tuition"
  | "law-education" | "topik" | "attendance";

export async function putStudentRecord(
  sno: string,
  domain: StudentRecordDomain,
  body: Record<string, unknown>,
): Promise<{ ok: boolean; recalc: string | null }> {
  return axiosInstance.put(`/students/${sno}/${domain}`, body).then((r) => r.data);
}

export async function deleteStudentRecord(
  sno: string,
  domain: StudentRecordDomain,
): Promise<{ ok: boolean; recalc: string | null }> {
  return axiosInstance.delete(`/students/${sno}/${domain}`).then((r) => r.data);
}

export const DEGREE_LABELS: Record<string, string> = {
  UNDERGRAD: "학부", MASTERS: "석사", DOCTORAL: "박사",
};
export const STATUS_LABELS: Record<string, string> = {
  ENROLLED: "재학", LEAVE: "휴학", GRADUATED: "졸업", EXPELLED: "제적",
};
