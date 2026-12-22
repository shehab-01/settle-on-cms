"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { SimpleTable } from "@/components/common/simple-table";
import { Notice } from "@/components/common/notice";
import { Pill } from "@/components/common/pill";
import { getIllegalReport, type IllegalReportRow } from "@/lib/api/illegal-stay";

const FLOW = ["담당자 확인", "출입국 신고", "학적 처리(제적)"];

export default function Page() {
  const [rows, setRows] = React.useState<IllegalReportRow[] | null>(null);
  React.useEffect(() => {
    getIllegalReport()
      .then(setRows)
      .catch(() => setRows([]));
  }, []);

  return (
    <>
      <PageHeader
        title="불법체류 신고 처리"
        subtitle="담당자 확인 → 출입국 신고 → 학적 처리 · 불법체류 확인 (양식 5) 기준"
        breadcrumb={["불법체류율", "신고 처리"]}
      />

      <div className="my-3 flex flex-wrap items-center gap-[7px]">
        {FLOW.map((step) => (
          <span key={step} className="flex items-center gap-[7px]">
            <span className="rounded-lg bg-slate-100 px-[15px] py-[9px] text-[11.5px] font-bold text-slate-600">
              {step}
            </span>
            <span className="text-[13px] text-slate-300">→</span>
          </span>
        ))}
        <span className="rounded-lg bg-green-lt px-[15px] py-[9px] text-[11.5px] font-bold text-green">
          처리 완료
        </span>
      </div>

      {rows !== null && rows.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white py-10 text-center text-xs text-slate-400">
          불법체류 확인 기록이 없습니다. 엑셀 업로드에서 (5) 불법체류 확인을 올리면 표시됩니다.
        </div>
      ) : (
        <SimpleTable
          columns={["학번", "이름", "국적", "확인일", "담당자", "처리상태"]}
          rows={(rows ?? []).map((r) => [
            r.id,
            r.name,
            r.nation,
            r.confirmedDate,
            r.staff,
            <Pill key={r.id} tone={r.status.tone}>
              {r.status.label}
            </Pill>,
          ])}
        />
      )}
      <Notice tone="warn">
        처리상태는 학생 기본정보 (양식 1)의 학적상태로 표시합니다: 자퇴·제적이면 학적 처리 완료, 아니면 학적 처리
        대기입니다. 양식 (5)에는 출입국 신고 여부 칸이 없어 신고 단계는 따로 표시하지 않습니다.
      </Notice>
    </>
  );
}
