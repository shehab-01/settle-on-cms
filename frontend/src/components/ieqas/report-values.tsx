"use client";

import * as React from "react";

import { SectionCard } from "@/components/common/section-card";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { marginText } from "@/components/ieqas/format";
import { indicatorOf, itemOf, Judgment, pct, ROW_LABEL, video30Value } from "@/components/ieqas/verdict-parts";
import { message } from "@/components/settings/year-check";
import { getVerdict, type IndicatorKey, type Track, type Verdict } from "@/lib/api/ieqas";

/** In the order of the 재단's form. */
const KEYS: Record<Track, IndicatorKey[]> = {
  new: ["tuition", "law_edu", "dropout", "lang_new", "lang_enrolled"],
  monitoring: ["dropout", "tuition", "law_edu", "lang_new", "lang_enrolled"],
  survey: ["tuition", "law_edu", "video30", "lang_new", "lang_enrolled"],
};

/** 보고서에 들어갈 값 (WO-33, 7-2): read-only and folded; the same verdict as 종합 판정. */
export function ReportValues({ track }: { track: Track }) {
  const [verdict, setVerdict] = React.useState<Verdict | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  React.useEffect(() => {
    getVerdict(track)
      .then(setVerdict)
      .catch((e) => setError(message(e, "불러오지 못했습니다.")));
  }, [track]);

  return (
    <SectionCard>
      <details>
        <summary className="cursor-pointer text-[13.5px] font-bold tracking-tight text-slate-800">
          보고서에 들어갈 값
          <span className="ml-1.5 text-[11.5px] font-medium text-slate-500">(읽기 전용 · 펼쳐서 확인)</span>
        </summary>
        {!verdict && <p className="mt-3 text-[12px] font-medium text-slate-400">{error ?? "불러오는 중…"}</p>}
        {verdict && (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-max border-collapse text-[12px]">
              <thead className="bg-slate-50 text-slate-500">
                <tr className="[&>th]:px-3 [&>th]:py-2 [&>th]:font-bold">
                  <th className="text-left">지표</th>
                  <th className="text-right">소명 전</th>
                  <th className="text-right">소명 후</th>
                  <th className="text-left">판정</th>
                </tr>
              </thead>
              <tbody>
                {KEYS[track].map((key) => {
                  const item = itemOf(verdict, key);
                  const ind = indicatorOf(verdict, key);
                  const margin = item?.state !== "missing" && marginText(ind?.after);
                  return (
                    <tr key={key} className="border-t border-slate-100 [&>td]:px-3 [&>td]:py-2">
                      <td className="font-semibold text-slate-800">{ROW_LABEL[key]}</td>
                      {key === "video30" ? (
                        <td colSpan={2} className="text-right font-bold text-slate-900">
                          {video30Value(item)}
                        </td>
                      ) : (
                        <>
                          <td className="text-right tabular-nums text-slate-700">{pct(ind?.before?.ratio)}</td>
                          <td className="text-right font-bold tabular-nums text-slate-900">{pct(ind?.after?.ratio)}</td>
                        </>
                      )}
                      <td>
                        <Judgment item={item} ind={ind} />
                        {margin && <span className="ml-2 text-[11px] font-semibold text-slate-400">{margin}</span>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-2 text-[11px] font-medium leading-[1.6] text-slate-500">
          한국법령 표에는 소명 전 값만 들어가고, 소명 후 값은 소명 내용 문장에 적힙니다. 값이 다르면{" "}
          <Link href={`/dashboard/indicators?track=${track}`} className="font-semibold text-blue hover:underline">
            종합 판정
          </Link>
          에서 확인하세요. 이 화면에서는 값을 고치지 않습니다.
        </p>
      </details>
    </SectionCard>
  );
}
