"use client";

import * as React from "react";

import { Pill } from "@/components/common/pill";
import { SectionCard } from "@/components/common/section-card";
import { TRACK_LABEL } from "@/components/ieqas/format";
import { PastResultsInput } from "@/components/ieqas/past-results-input";
import { getVerdictHistory, type VerdictYear } from "@/lib/api/indicators";
import { openYear } from "@/lib/eval-year";
import { cn } from "@/lib/utils";
import { useYearStore } from "@/stores/year-store";

const STATE: Record<VerdictYear["state"], string> = {
  current: "진행 중",
  draft: "초안",
  input: "지난 연도 입력 중",
  results: "결과만 입력됨",
};
const HEAD = ["평가연도", "신청 트랙", "판정", "핵심 충족", "상태", ""];

/** 연도별 종합 판정 이력 (WO-Y11, wireframe v4 A). A row opens its year; a year with only typed results has nothing to open,
 * so its values are in the row. */
export function VerdictHistory({ ready }: { ready: unknown }) {
  const shown = useYearStore((s) => s.year);
  const current = useYearStore((s) => s.current);
  const [rows, setRows] = React.useState<VerdictYear[] | null>(null);
  const [failed, setFailed] = React.useState(false);

  const load = React.useCallback(() => {
    getVerdictHistory()
      .then((r) => {
        setRows(r);
        setFailed(false);
      })
      .catch(() => setFailed(true));
  }, []);

  // after the verdict of the year on the screen, which is calculated when it is asked for
  React.useEffect(() => {
    if (ready) load();
  }, [ready, load]);

  return (
    <SectionCard title="연도별 종합 판정 이력" className="mb-4">
      {failed && <p className="text-[12px] font-semibold text-red">이력을 불러오지 못했습니다.</p>}
      {rows && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-max border-collapse text-[12px]">
            <thead className="bg-slate-50 text-left text-slate-500">
              <tr>
                {HEAD.map((h) => (
                  <th key={h} className="px-3 py-2 font-bold">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const here = r.year === shown;
                const opens = !here && r.state !== "results";
                const open = () => openYear(r.year === current ? null : r.year);
                return (
                  <React.Fragment key={r.year}>
                    <tr
                      onClick={opens ? open : undefined}
                      className={cn("border-t border-slate-100", here && "bg-blue-lt/40", opens && "cursor-pointer hover:bg-slate-50")}
                    >
                      <td className="px-3 py-2 font-extrabold tabular-nums text-slate-800">{r.year}</td>
                      <td className="px-3 py-2 text-slate-700">{r.track ? TRACK_LABEL[r.track] : "—"}</td>
                      <td className="px-3 py-2">
                        {r.verdict ? <Pill tone={r.tone}>{r.verdict}</Pill> : <span className="text-slate-400">—</span>}
                      </td>
                      <td className="px-3 py-2 tabular-nums text-slate-700">{r.core ?? "—"}</td>
                      <td className="px-3 py-2 text-slate-600">{r.closed ? "마감" : STATE[r.state]}</td>
                      <td className="px-3 py-2 text-right text-[11.5px] font-semibold">
                        {here ? (
                          <span className="text-slate-500">현재 화면</span>
                        ) : opens ? (
                          <button type="button" className="text-blue hover:underline">
                            {r.state === "draft" ? "초안 열기 ›" : r.closed ? "읽기 전용 ›" : "열기 ›"}
                          </button>
                        ) : (
                          <span className="text-slate-400">상세 없음</span>
                        )}
                      </td>
                    </tr>
                    {r.values.length > 0 && (
                      <tr>
                        <td />
                        <td colSpan={HEAD.length - 1} className="px-3 pb-2 text-[11.5px] font-medium text-slate-500">
                          {r.values.map((v) => `${v.label} ${v.value}%`).join(" · ")}
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-[11px] font-medium leading-[1.6] text-slate-500">
        행을 누르면 그 연도로 바뀝니다. 지난 연도는 그해 신청한 트랙만 보이고, 숫자만 입력한 연도는 판정과 지표값만 보입니다.
      </p>
      <PastResultsInput onSaved={load} />
    </SectionCard>
  );
}
