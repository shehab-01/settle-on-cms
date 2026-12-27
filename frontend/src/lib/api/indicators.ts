import type { PillTone } from "@/components/common/pill";
import { axiosInstance } from "@/lib/api/client";
import type { Track } from "@/lib/api/ieqas";

/**
 * Certification summary — the 5개 지표 종합 verdict. Reads stored indicator_results
 * (a single GET; no recalc). Shape mirrors the backend /indicators/summary 1:1.
 *
 * An indicator is `null` when it has no result yet (nothing uploaded/recalced for
 * it) — the screen renders those as "데이터 없음" rather than a fake pass/fail.
 */
export type SummaryIndicator = {
  passed: boolean;
  value: string; // e.g. "0.80" (percent, no % sign)
  numerator: number | null;
  denominator: number | null;
  risk_status: string | null;
  // dashboard extras (present when a threshold matched)
  judge_type?: string | null; // COUNT | RATIO
  comparator?: string | null; // LT | LTE | GT | GTE
  threshold_value?: string | null;
  value_label?: string | null; // "20%" | "1명"
  threshold_label?: string | null; // "8% 미만" | "1명 이하"
  basis_label?: string | null; // "4년제 · 100명 미만"
} | null;

export type TenantContext = {
  school_type: string;
  region: string;
  enrollment_count: number;
  certification_status: string;
};

export type CertificationSummary = {
  tenant: string;
  eval_year: number;
  certified: boolean;
  tenant_context: TenantContext;
  mandatory: {
    illegal_stay: SummaryIndicator;
    passed: boolean;
    /** 편람 완화 기준 적용 시(중도탈락 통과 → 불법체류율 3%/4% 미만) 채워짐 */
    relaxed?: {
      applied: boolean;
      ratio: string;
      threshold_label: string;
      reason: string;
    } | null;
  };
  core: {
    dropout: SummaryIndicator;
    tuition: SummaryIndicator;
    law_education: SummaryIndicator;
    language: {
      passed: boolean;
      new: SummaryIndicator;
      enrolled: SummaryIndicator;
    };
    passed_flags: Record<string, boolean>;
    passed_count: number;
    required: number;
    ok: boolean;
  };
};

export async function getCertificationSummary(): Promise<CertificationSummary> {
  return axiosInstance
    .get<CertificationSummary>("/indicators/summary")
    .then((r) => r.data);
}

/**
 * Indicator trends — value series across eval years (from indicator_results:
 * past years imported via /indicators/history/import, current year from recalc).
 * Keyed by indicator_code; language split into LANGUAGE_NEW / LANGUAGE_ENROLLED.
 */
export type TrendPoint = { label: string; value: number | null; passed: boolean | null };
export type IndicatorTrends = Record<string, TrendPoint[]>;

export async function getIndicatorTrends(): Promise<IndicatorTrends> {
  return axiosInstance.get<IndicatorTrends>("/indicators/trends").then((r) => r.data);
}

/** Per-year 연도별 인증 결과, derived from indicator_results (newest first). */
export type HistYearRow = {
  year: string;
  title: string;
  sub: string;
  badge_label: string;
  badge_tone: string; // green | amber | red | slate
};

export async function getIndicatorHistoryYears(): Promise<HistYearRow[]> {
  return axiosInstance
    .get<HistYearRow[]>("/indicators/history/years")
    .then((r) => r.data);
}

/** One year of 연도별 종합 판정 이력 (WO-Y11). */
export type VerdictYear = {
  year: number;
  track: Track | null;
  verdict: string | null;
  tone: PillTone;
  /** "3 / 4", or null where the track does not count 핵심 지표 */
  core: string | null;
  /** results = from before SettleOn, only the results were typed */
  state: "current" | "draft" | "input" | "results";
  closed: boolean;
  values: { label: string; value: number; passed: boolean | null }[];
};

export async function getVerdictHistory(): Promise<VerdictYear[]> {
  return axiosInstance.get<VerdictYear[]>("/indicators/history/verdicts").then((r) => r.data);
}

export type PastResultsImport = {
  imported: number;
  errors: { file: string; row: number; message: string }[];
  /** per year in the files: how many of the 5 지표 it has now */
  years: { year: number; entered: number; of: number; missing: string[] }[];
};

/** 지난 연도 결과 입력 (WO-R8). */
export async function importPastResults(files: File[]): Promise<PastResultsImport> {
  const fd = new FormData();
  files.forEach((f) => fd.append("file", f));
  return axiosInstance
    .post<PastResultsImport>("/indicators/history/import", fd, {
      headers: { "Content-Type": "multipart/form-data" },
    })
    .then((r) => r.data);
}
