import { seeded, pick, ri, studentId, studentName, NATIONS } from "@/lib/seeded";
import { axiosInstance } from "@/lib/api/client";
import type { PillTone } from "@/components/common/pill";

const VISA_TYPES = ["D-2", "D-10", "E-7", "F-2"] as const;

export type VisaListRow = {
  id: string;
  name: string;
  nation: string;
  visa: string;
  expDate: string;
};

/** 비자유형별 명단 (샘플 60명, seed 7007). Kept for reference; not used now that
 *  getVisaList() is live. */
export function generateVisaList(): VisaListRow[] {
  const rng = seeded(7007);
  const rows: VisaListRow[] = [];
  for (let i = 0; i < 60; i++) {
    const id = studentId(rng, i);
    const name = studentName(rng);
    const nation = pick(rng, NATIONS);
    const visa = pick(rng, VISA_TYPES);
    const expDate =
      "2027." + String(ri(rng, 1, 12)).padStart(2, "0") + "." + String(ri(rng, 1, 28)).padStart(2, "0");
    rows.push({ id, name, nation, visa, expDate });
  }
  return rows;
}

export type VisaExpireRow = {
  id: string;
  name: string;
  visa: string;
  expDate: string;
  dday: number;
  tone: PillTone;
};

/** 만료임박 42명 = 90일14 + 60일23 + 30일5 (seed 8008). Kept for reference. */
export function generateVisaExpireList(): VisaExpireRow[] {
  const rng = seeded(8008);
  const rows: VisaExpireRow[] = [];
  for (let i = 0; i < 42; i++) {
    const id = studentId(rng, i);
    const name = studentName(rng);
    let dday: number, tone: PillTone;
    if (i < 14) {
      dday = ri(rng, 61, 90); tone = "amber";
    } else if (i < 37) {
      dday = ri(rng, 31, 60); tone = "orange";
    } else {
      dday = ri(rng, 1, 30); tone = "red";
    }
    const expDate = "2026.0" + ri(rng, 7, 9) + "." + String(ri(rng, 1, 28)).padStart(2, "0");
    rows.push({ id, name, visa: "D-2", expDate, dday, tone });
  }
  return rows;
}

/** Live: backend /visa/list already returns VisaListRow[]. */
export async function getVisaList(): Promise<VisaListRow[]> {
  return axiosInstance.get<VisaListRow[]>("/visa/list").then((r) => r.data);
}

/** Live: backend /visa/expire already returns VisaExpireRow[] (dday + tone). */
export async function getVisaExpireList(): Promise<VisaExpireRow[]> {
  return axiosInstance.get<VisaExpireRow[]>("/visa/expire").then((r) => r.data);
}

export type VisaSummary = {
  total: number;
  by_type: { type: string; count: number }[];
};

/** Live: visa-type distribution for the 비자 대시보드 + home chart. */
export async function getVisaSummary(): Promise<VisaSummary> {
  return axiosInstance.get<VisaSummary>("/visa/summary").then((r) => r.data);
}

/* ── static reference data (no backend yet; still local) ── */

export const VISA_FLOW = [
  { label: "D-2→D-10", value: 42 },
  { label: "D-10→E-7", value: 11 },
  { label: "D-10→F-2", value: 28 },
  { label: "E-7→F-2", value: 9 },
];

export const VISA_CHANGE = [
  { id: "20211023", name: "Kim(중국적) M.", cur: "D-2", next: "D-10", date: "2026.08.15", status: { label: "서류준비중", tone: "amber" as PillTone } },
  { id: "20191002", name: "Choi(중국적) R.", cur: "D-10", next: "E-7", date: "2026.07.30", status: { label: "접수완료", tone: "blue" as PillTone } },
  { id: "20201144", name: "Sato K.", cur: "D-10", next: "F-2", date: "2026.09.10", status: { label: "서류준비중", tone: "amber" as PillTone } },
];

export const VISA_EXTENSION = [
  { id: "20221045", name: "Pham T.", visa: "D-2", expDate: "2026.07.02", applyDate: "-", status: { label: "미신청", tone: "red" as PillTone } },
  { id: "20231210", name: "Li Y.", visa: "D-2", expDate: "2026.09.01", applyDate: "2026.06.20", status: { label: "심사중", tone: "amber" as PillTone } },
  { id: "20231034", name: "Nguyen V.", visa: "D-2", expDate: "2027.03.01", applyDate: "2026.05.10", status: { label: "승인완료", tone: "green" as PillTone } },
];

export const VISA_APPOINTMENT = [
  { id: "20231210", name: "Li Y.", reason: "체류기간 연장", datetime: "2026.07.03 10:00", org: "서울출입국·외국인청", status: { label: "예약확정", tone: "blue" as PillTone } },
  { id: "20221045", name: "Pham T.", reason: "체류기간 연장(긴급)", datetime: "예약 필요", org: "-", status: { label: "예약 미완료", tone: "red" as PillTone } },
];
