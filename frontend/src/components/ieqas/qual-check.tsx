"use client";

import { Notice } from "@/components/common/notice";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { QUAL_LOOK, qualHref, QualPill } from "@/components/qualitative/state";
import type { QualOverview, QualState } from "@/lib/api/qualitative";

const ORDER: QualState[] = ["done", "na", "writing", "none"];

/** 정성 점검 (WO-33, 7-2): how far the six 정성 지표 are and the way to each unfinished one; it never blocks the report. */
export function QualCheck({ qual }: { qual: QualOverview }) {
  const todo = qual.indicators.filter((i) => i.state === "none" || i.state === "writing" || i.needs_reason);
  return (
    <div className="mt-3">
      <Notice tone="info">
        <b>정성 6개 지표</b>는 &quot;정성 실적 자료&quot;에 입력한 내용이 같은 파일에 들어갑니다. 정량은 자동 작성됩니다.
      </Notice>
      <div className="mt-3 flex items-center gap-3">
        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100">
          <div className="h-full bg-green" style={{ width: `${(qual.settled / qual.total) * 100}%` }} />
        </div>
        <span className="text-[12px] font-bold text-slate-700">
          정성 {qual.settled} / {qual.total} 완료
        </span>
      </div>
      <dl className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {ORDER.map((state) => (
          <div key={state} className="flex items-baseline gap-2 rounded-lg border border-slate-200 px-3 py-2">
            <dt className="order-2 text-[11.5px] font-medium text-slate-500">{QUAL_LOOK[state].text}</dt>
            <dd className="text-[15px] font-bold tabular-nums text-slate-900">
              {qual.indicators.filter((i) => i.state === state).length}
            </dd>
          </div>
        ))}
      </dl>
      {todo.length > 0 && (
        <ul className="mt-2 divide-y divide-slate-100">
          {todo.map((i) => (
            <li key={i.code} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-[12px]">
              <span className="w-10 shrink-0 font-medium text-slate-500">{i.no}</span>
              <span className="min-w-[160px] flex-1 font-semibold text-slate-800">{i.name}</span>
              <QualPill of={i} />
              <Link href={qualHref("report", i.code)} className="font-semibold text-blue hover:underline">
                입력하러 가기
              </Link>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-2 text-[11.5px] font-medium leading-[1.6] text-slate-500">
        {todo.length > 0
          ? "덜 끝난 지표가 있어도 보고서는 만들 수 있습니다. 이때는 파일 이름에 \"초안\"이 붙고, 빈 지표 자리에는 \"미작성\"이 표시됩니다."
          : "6개 지표가 모두 끝났습니다. 제출용 보고서를 만들 수 있습니다."}
      </p>
    </div>
  );
}
