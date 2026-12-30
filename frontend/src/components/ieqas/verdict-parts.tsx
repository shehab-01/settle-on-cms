import { Pill } from "@/components/common/pill";
import { fmtRatio, judgmentLook } from "@/components/ieqas/format";
import type { IndicatorKey, IndicatorSummary, Verdict, VerdictItem } from "@/lib/api/ieqas";

/** What 종합 판정 and the 보고서에 들어갈 값 of 보고서 생성 both show of a verdict. */

export const ROW_LABEL: Partial<Record<IndicatorKey, string>> = {
  dropout: "중도탈락률",
  tuition: "등록금 부담률",
  law_edu: "한국법령 이수율",
  lang_new: "언어능력 · 신입",
  lang_enrolled: "언어능력 · 재학",
  video30: "단순동영상 30% 규정",
};

export function indicatorOf(verdict: Verdict, key: string): IndicatorSummary | undefined {
  return verdict.indicators?.find((i) => i.indicator === key);
}

export function itemOf(verdict: Verdict, key: string): VerdictItem | undefined {
  return verdict.detail.items.find((i) => i.key === key);
}

export function Judgment({ item, ind }: { item?: VerdictItem; ind?: IndicatorSummary }) {
  if (!item) return <span className="text-slate-300">—</span>;
  const look = item.state === "missing" ? judgmentLook(null, "missing_input") : judgmentLook(item.judgment, ind?.after?.status);
  const afterOnly = item.judgment === "met" && item.before_judgment && item.before_judgment !== "met";
  return (
    <Pill tone={look.tone}>
      {look.text}
      {afterOnly ? " (소명 후)" : ""}
    </Pill>
  );
}

export function pct(v: string | null | undefined): string {
  return v === null || v === undefined ? "—" : `${fmtRatio(v)}%`;
}

export function video30Value(item?: VerdictItem): string {
  if (!item || item.state === "missing") return "입력 없음";
  return item.judgment === "not_poor" ? "규정 있음" : "규정 없음";
}
