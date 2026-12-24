import type { PillTone } from "@/components/common/pill";
import type { IndicatorKey, Judgment, Stage, Track, Verdict, VerdictValue } from "@/lib/api/ieqas";
import { draftMarked } from "@/stores/year-store";

export const TRACK_LABEL: Record<Track, string> = {
  new: "신규 인증",
  monitoring: "모니터링",
  survey: "실태조사",
};

export const VERDICT_TONE: Record<VerdictValue, PillTone> = {
  pass: "green",
  not_designated: "green",
  fail: "red",
  designated: "red",
  fail_candidate: "red",
  incomplete: "orange",
  on_hold: "blue",
};

/** Each indicator's screen. */
export const DETAIL_HREF: Partial<Record<IndicatorKey, string>> = {
  illegal_stay: "/dashboard/illegal-stay",
  dropout: "/dashboard/dropout",
  tuition: "/dashboard/tuition",
  law_edu: "/dashboard/law-education",
  lang_new: "/dashboard/language",
  lang_enrolled: "/dashboard/language?tab=enrolled",
};

/** The track's count against its rule: 모니터링 핵심 충족, 실태조사 핵심 부실, 신규 평가영역 충족. */
export function trackProgress(v: Verdict): { value: string; sub: string; short: string } {
  const c = v.detail.counts;
  if (v.track === "monitoring")
    return { value: `${c.good}/${c.of}`, sub: `핵심 지표 충족 (${c.required}개 이상 필요)`, short: `핵심 ${c.good}/${c.of} 충족` };
  if (v.track === "survey")
    return { value: `${c.poor}/${c.of}`, sub: `핵심 지표 부실 (${c.threshold}개 이상이면 지정)`, short: `부실 ${c.poor}/${c.of}` };
  const areas = v.detail.areas ?? [];
  const met = areas.filter((a) => a.status === "met").length;
  return { value: `${met}/${areas.length}`, sub: "평가영역 2/3 충족", short: `영역 ${met}/${areas.length} 충족` };
}

/** The header pill for the school's track. */
export const TRACK_PILL: Record<Track, { text: string; tone: PillTone }> = {
  monitoring: { text: "인증유지대학 · 모니터링", tone: "green" },
  new: { text: "신규 인증 신청", tone: "blue" },
  survey: { text: "실태조사 대상", tone: "amber" },
};

/** One line under a track verdict: what was counted against what the track needs. */
export function verdictSummary(verdict: Verdict): string {
  const d = verdict.detail;
  const basic = d.basic.state === "good" ? "기본요건 충족" : d.basic.state === "bad" ? "기본요건 미충족" : "기본요건 확인 필요";
  if (verdict.track === "monitoring") return `${basic} · 핵심 ${d.counts.of}개 중 ${d.counts.good}개 충족`;
  if (verdict.track === "survey") return `핵심 ${d.counts.of}개 중 부실 ${d.counts.poor}개 (${d.counts.threshold}개 이상이면 대상)`;
  return `${basic}. 3개 영역(A·B·C)은 각각 세부 지표의 2/3 이상 충족이 필요하며, 정성지표(Phase 1-B)와 보고서 항목이 입력되어야 확정됩니다.`;
}

/** The official form sheet each indicator sits on, per track (wireframe v2: "양식(A-3 / 핵심2 / 핵심1)"). */
const FORM_CODE: Partial<Record<IndicatorKey, Record<Track, string | null>>> = {
  tuition: { new: "A-3", monitoring: "핵심2", survey: "핵심1" },
  law_edu: { new: "B-1", monitoring: "핵심3", survey: "핵심2" },
  lang_new: { new: "C-2", monitoring: "핵심4", survey: "핵심4" },
  lang_enrolled: { new: "C-2", monitoring: "핵심4", survey: "핵심5" },
  dropout: { new: "C-1", monitoring: "핵심1", survey: null },
  video30: { new: "B-2", monitoring: null, survey: "핵심3" },
};

export function formCode(key: IndicatorKey, track: Track): string | null {
  return FORM_CODE[key]?.[track] ?? null;
}

export function formCodes(key: IndicatorKey): string {
  const codes = FORM_CODE[key];
  if (!codes) return "";
  return (["new", "monitoring", "survey"] as Track[])
    .map((t) => codes[t])
    .filter((c): c is string => !!c)
    .join(" / ");
}

/** "2025-2" → "2025년도 2학기" (the forms' 학기 text). */
export function termLabel(term: string | null | undefined): string {
  if (!term) return "";
  const m = /^(\d{4})-(\d)$/.exec(term);
  return m ? `${m[1]}년도 ${m[2]}학기` : term;
}

export function fmtInt(v: number | string | null | undefined): string {
  if (v === null || v === undefined || v === "") return "—";
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n.toLocaleString("ko-KR") : String(v);
}

export function fmtRatio(v: string | null | undefined): string {
  if (v === null || v === undefined) return "—";
  const n = Number(v);
  return Number.isFinite(n) ? n.toFixed(2) : v;
}

/** 여유폭 next to a judgment: positive = on the good side of the threshold. */
export function marginText(stage: Pick<Stage, "margin" | "unit"> | null | undefined): string | null {
  if (!stage || stage.margin === null || stage.margin === undefined) return null;
  const n = Number(stage.margin);
  if (!Number.isFinite(n)) return null;
  const unit = stage.unit === "%" ? "%p" : (stage.unit ?? "");
  const abs = Math.abs(n).toLocaleString("ko-KR", { maximumFractionDigits: 2 });
  return n >= 0 ? `여유 ${abs}${unit}` : `부족 ${abs}${unit}`;
}

export type JudgmentLook = { text: string; tone: "green" | "red" | "orange" | "slate" | "amber" };

export function judgmentLook(judgment: Judgment, status?: Stage["status"]): JudgmentLook {
  if (status === "missing_input") return { text: "확정 불가", tone: "orange" };
  if (status === "excluded") return { text: "제외", tone: "slate" };
  switch (judgment) {
    case "met":
      return { text: "충족", tone: "green" };
    case "not_met":
      return { text: "미충족", tone: "red" };
    case "not_poor":
      return { text: "정상", tone: "green" };
    case "poor":
      return { text: "부실", tone: "red" };
    default:
      return { text: "—", tone: "slate" };
  }
}

/** One line of the "SettleOn 확인" box; "excluded" = a row the rules leave out (not a data error). */
export type Check = { tone: "ok" | "check" | "error" | "excluded"; text: string };

/** Stage warnings as checks: data problems are 오류, the rest 확인. */
export function warningChecks(stage: Stage | null | undefined): Check[] {
  return (stage?.warnings ?? []).map((w) => ({
    tone: /확정 불가|업로드 필요|입력 필요|산출 불가/.test(w) ? "error" : "check",
    text: w,
  }));
}

/** "등록금_세부현황.csv" → "등록금_세부현황_2025.csv" (WO-Y5: downloads name their 평가연도, and that it is a 초안). */
export function withYear(filename: string, year: number): string {
  return draftMarked(filename.replace(/(\.[a-z]+)$/, `_${year}$1`));
}

/** CSV with a BOM so Excel opens Korean text correctly. */
export function downloadCsv(filename: string, header: string[], rows: (string | number | null | undefined)[][]) {
  const esc = (v: string | number | null | undefined) => {
    const s = v === null || v === undefined ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const text = [header, ...rows].map((r) => r.map(esc).join(",")).join("\r\n");
  const blob = new Blob(["\uFEFF" + text], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/** The form's 비고(소명자) cell: "소명자: 사유 (메모)". The upload reads the same text back. */
/** 소명 codes a 위원회 decides (영어권, 기타): counted before the 심의, so the screens say so (WO-V6, V10). */
export const COUNCIL_CODES: Record<string, number[]> = { lang_new: [9, 10], lang_enrolled: [8, 9], dropout: [3] };
export const COUNCIL_TEXT = "위원회 심의 대상";

export function isCouncilCode(indicator: string, code: number | null | undefined): boolean {
  return code != null && !!COUNCIL_CODES[indicator]?.includes(code);
}

export function claimNote(r: { is_claim: boolean; claim_label?: string | null; claim_memo?: string | null }): string {
  if (!r.is_claim) return "";
  const memo = r.claim_memo ? (r.claim_label ? ` (${r.claim_memo})` : r.claim_memo) : "";
  return r.claim_label || memo ? `소명자: ${r.claim_label ?? ""}${memo}` : "소명자";
}
