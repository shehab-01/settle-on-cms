import * as React from "react";

import { Pill } from "@/components/common/pill";
import { cn } from "@/lib/utils";

import type { Check, JudgmentLook } from "./format";

const TAG: Record<Check["tone"], { text: string; className: string }> = {
  ok: { text: "일치", className: "bg-green-lt text-green" },
  check: { text: "확인", className: "bg-amber-lt text-amber-ink" },
  error: { text: "오류", className: "bg-red-lt text-red" },
  excluded: { text: "제외", className: "bg-slate-100 text-slate-500" },
};

/** "SettleOn 확인" (wireframe v2): what SettleOn checked, then the 판정 기준 and the result. */
export function SettleOnChecks({
  checks,
  basis,
  result,
  resultText,
}: {
  checks: Check[];
  basis?: React.ReactNode;
  result?: JudgmentLook;
  resultText?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="mb-2.5 text-[13px] font-bold text-slate-800">SettleOn 확인</div>
      {checks.length === 0 ? (
        <div className="text-[11.5px] font-medium text-slate-400">확인할 항목이 없습니다.</div>
      ) : (
        <ul className="flex flex-col gap-1.5">
          {checks.map((c, i) => (
            <li key={i} className="flex items-start gap-2 text-[11.5px] font-medium leading-[1.55] text-slate-700">
              <span className={cn("mt-px shrink-0 rounded px-1.5 py-px text-[10px] font-bold", TAG[c.tone].className)}>
                {TAG[c.tone].text}
              </span>
              <span>{c.text}</span>
            </li>
          ))}
        </ul>
      )}
      {(basis || result) && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
          <span className="text-[11.5px] font-semibold text-slate-500">{basis}</span>
          {result && (
            <Pill tone={result.tone}>
              {result.text}
              {resultText ? ` (${resultText})` : ""}
            </Pill>
          )}
        </div>
      )}
    </div>
  );
}
