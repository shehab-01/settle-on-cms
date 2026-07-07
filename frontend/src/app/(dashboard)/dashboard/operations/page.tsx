"use client";

import * as React from "react";

import { PageHeader } from "@/components/common/page-header";
import { SectionCard } from "@/components/common/section-card";
import { DataTable, type Column } from "@/components/common/data-table";
import { Pill } from "@/components/common/pill";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  getEvidence,
  updateEvidence,
  EVIDENCE_STATUS_OPTIONS,
  type EvidenceRow,
  type EvidenceSummary,
  type EvidenceStatus,
} from "@/lib/api/evidence";
import { cn } from "@/lib/utils";

const COLUMNS: Column[] = [
  { header: "자료명" },
  { header: "지표" },
  { header: "시트" },
  { header: "버전" },
  { header: "제출 상태" },
  { header: "담당자" },
  { header: "최종수정일" },
];

const KPIS: { key: keyof EvidenceSummary; label: string; tone: string }[] = [
  { key: "total", label: "전체 자료", tone: "text-slate-800" },
  { key: "missing", label: "미작성", tone: "text-red" },
  { key: "reviewed", label: "검토완료", tone: "text-blue" },
  { key: "submitted", label: "제출완료", tone: "text-green" },
];

export default function Page() {
  const [rows, setRows] = React.useState<EvidenceRow[]>([]);
  const [summary, setSummary] = React.useState<EvidenceSummary | null>(null);

  React.useEffect(() => {
    getEvidence()
      .then((r) => {
        setRows(r.items);
        setSummary(r.summary);
      })
      .catch(() => {});
  }, []);

  async function onStatus(id: string, status: EvidenceStatus) {
    // optimistic
    setRows((rs) => rs.map((r) => (r.id === id ? { ...r, status } : r)));
    try {
      const updated = await updateEvidence(id, { status });
      setRows((rs) => rs.map((r) => (r.id === id ? updated : r)));
      const fresh = await getEvidence();
      setSummary(fresh.summary);
    } catch {
      const fresh = await getEvidence();
      setRows(fresh.items);
      setSummary(fresh.summary);
    }
  }

  return (
    <>
      <PageHeader
        title="증빙자료 관리대장"
        subtitle="지표별 증빙자료를 한 곳에서 조회 · 제출상태 관리 (교육부 제출 전 최종점검)"
        breadcrumb={["운영센터", "증빙자료"]}
      />

      <div className="mb-[18px] grid grid-cols-2 gap-3 lg:grid-cols-4">
        {KPIS.map((k) => (
          <div
            key={k.key}
            className="rounded-xl border border-slate-100 bg-white px-[18px] py-4 shadow-[0_1px_2px_rgba(16,24,40,.05)]"
          >
            <div className="mb-[7px] text-[11.5px] font-bold text-slate-400">{k.label}</div>
            <div className={cn("text-[25px] font-extrabold tracking-[-.4px]", k.tone)}>
              {summary ? summary[k.key] : "–"}
              <span className="text-[13px] font-semibold text-slate-400"> 건</span>
            </div>
          </div>
        ))}
      </div>

      <SectionCard title="증빙자료 통합 관리">
        <DataTable
          columns={COLUMNS}
          rows={rows}
          unit="건"
          renderRow={(r) => (
            <>
              <td>{r.title}</td>
              <td>{r.indicator}</td>
              <td className="text-slate-400">{r.related_sheet ?? "-"}</td>
              <td className="text-slate-400">{r.version}</td>
              <td>
                <Select value={r.status} onValueChange={(v) => onStatus(r.id, v as EvidenceStatus)}>
                  <SelectTrigger className="h-auto w-auto min-w-[92px] gap-1 border-none px-0 py-0 shadow-none focus:ring-0">
                    <Pill tone={r.tone}>{r.status_label}</Pill>
                  </SelectTrigger>
                  <SelectContent>
                    {EVIDENCE_STATUS_OPTIONS.map((o) => (
                      <SelectItem key={o.value} value={o.value} className="text-xs">
                        {o.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </td>
              <td>{r.manager}</td>
              <td className="text-slate-400">{r.last_modified}</td>
            </>
          )}
        />
      </SectionCard>
    </>
  );
}
