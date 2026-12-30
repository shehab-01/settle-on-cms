"use client";

import * as React from "react";

import { Notice } from "@/components/common/notice";
import { SectionCard } from "@/components/common/section-card";
import { TenantLink as Link } from "@/components/common/tenant-link";
import type { QualOverview } from "@/lib/api/qualitative";

function treeOf({ zip, folders }: QualOverview["proofs"]): string {
  return [
    zip,
    ...folders.flatMap((f) => [
      `├─ ${f.name}/`,
      ...(f.files.length ? f.files.map((x) => `│    ${x.name}${x.page ? `   ← 보고서 ${x.page}쪽` : ""}`) : ["│    (증빙 없음)"]),
    ]),
  ].join("\n");
}

/** 별첨2 묶기 미리보기: the names and the order the server will use for the zip (WO-33, 5). */
export function BundleCard({ proofs }: { proofs: QualOverview["proofs"] }) {
  const [copied, setCopied] = React.useState<string | null>(null);
  const tree = treeOf(proofs);
  const missing = proofs.missing_pages;
  return (
    <SectionCard title="별첨2 증빙 자료 묶음 미리보기">
      <p className="mb-3 text-[12px] font-medium leading-[1.7] text-slate-500">
        재단 제출 요령: 증빙은 보고서 목차 순서에 맞춰 정리하고, 파일 이름에 대학명을 넣고, 파일이 많으면 압축 파일 1개로
        냅니다.
      </p>
      <pre className="overflow-x-auto rounded-lg border border-slate-200 bg-slate-50 p-3 font-mono text-[12px] leading-[1.7] text-slate-700">
        {tree}
      </pre>
      <div className="mt-2.5 flex flex-wrap items-center gap-3 text-[12px] font-medium text-slate-500">
        <span className="flex-1">
          증빙 {proofs.count}개 포함{missing.length ? ` · 쪽수 미입력 ${missing.length}개` : ""}
        </span>
        {copied && <span role="status">{copied}</span>}
        <button
          type="button"
          onClick={() =>
            void (async () => {
              try {
                await navigator.clipboard.writeText(tree);
                setCopied("목록을 복사했습니다");
              } catch {
                setCopied("복사하지 못했습니다");
              }
            })()
          }
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-[12px] font-bold text-slate-600 hover:text-blue"
        >
          목록 복사
        </button>
      </div>
      {missing.length > 0 && <Notice tone="warn">보고서에 적을 쪽수가 비어 있는 파일: {missing.join(", ")}</Notice>}
      <Notice tone="info">
        이 화면은 미리보기만 합니다. 압축 파일은 <b>제출 파일 준비</b>에서 내려받습니다.{" "}
        <Link href="/dashboard/report?track=new" className="whitespace-nowrap font-bold underline">
          제출 파일 준비에서 내려받기 →
        </Link>
      </Notice>
    </SectionCard>
  );
}
