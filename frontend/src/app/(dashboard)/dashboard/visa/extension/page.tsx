"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { KpiCard, KpiGrid } from "@/components/common/kpi-card";
import { SimpleTable } from "@/components/common/simple-table";
import { Pill } from "@/components/common/pill";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
} from "@/components/ui/select";
import {
  EXT_STATUS_OPTIONS,
  getVisaExtension,
  patchVisaWorkflow,
  type VisaExtensionSummary,
} from "@/data/visa";

const unit = (n: number) => (
  <>
    {n}
    <span className="text-[13px] font-semibold text-slate-400"> 명</span>
  </>
);

const today = () => new Date().toISOString().slice(0, 10);

export default function Page() {
  const [data, setData] = React.useState<VisaExtensionSummary | null>(null);

  const load = React.useCallback(() => {
    getVisaExtension().then(setData).catch(() => {});
  }, []);
  React.useEffect(() => load(), [load]);

  async function setStatus(studentNo: string, value: string) {
    const status = value === "NONE" ? null : value;
    await patchVisaWorkflow(studentNo, {
      extension_status: status,
      // 신청 이력이 새로 생기면 신청일을 오늘로 기본 기록 (미신청으로 되돌리면 제거)
      ...(status === null ? { extension_apply_date: null } : {}),
      ...(status === "APPLIED" ? { extension_apply_date: today() } : {}),
    });
    load();
  }

  return (
    <>
      <PageHeader title="체류기간 연장 신청 현황" breadcrumb={["비자 관리", "체류연장 신청현황"]} />
      <KpiGrid cols={4}>
        <KpiCard label="신청 완료" value={unit(data?.applied ?? 0)} valueTone="good" />
        <KpiCard label="심사 중" value={unit(data?.reviewing ?? 0)} valueTone="warn" />
        <KpiCard label="미신청 (90일 이내 만료)" value={unit(data?.notApplied ?? 0)} valueTone="bad" />
        <KpiCard label="미신청 (체류기간 경과)" value={unit(data?.expired ?? 0)} valueTone="bad" />
      </KpiGrid>
      {data && data.rows.length > 0 ? (
        <SimpleTable
          columns={["학번", "이름", "비자유형", "만료일", "연장신청일", "처리상태"]}
          rows={data.rows.map((r) => [
            r.id,
            r.name,
            r.visa,
            r.expDate,
            r.applyDate,
            <Select
              key={r.id}
              value={r.statusCode || "NONE"}
              onValueChange={(v) => setStatus(r.id, v)}
            >
              <SelectTrigger className="h-7 w-auto min-w-[110px] border-none bg-transparent p-0 shadow-none">
                <Pill tone={r.status.tone}>{r.status.label}</Pill>
              </SelectTrigger>
              <SelectContent>
                {EXT_STATUS_OPTIONS.map((o) => (
                  <SelectItem key={o.value} value={o.value} className="text-xs">{o.label}</SelectItem>
                ))}
              </SelectContent>
            </Select>,
          ])}
        />
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white py-10 text-center text-xs text-slate-400">
          만료 예정(180일 이내) 또는 연장 신청 이력이 있는 학생이 없습니다.
        </div>
      )}
    </>
  );
}
