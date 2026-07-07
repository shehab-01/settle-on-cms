"use client";

import * as React from "react";

import { DataTable, type Column } from "@/components/common/data-table";
import { Pill } from "@/components/common/pill";
import { getEvidence, type EvidenceRow } from "@/lib/api/evidence";

const DOC_COLUMNS: Column[] = [
  { header: "자료명" },
  { header: "관련 지표" },
  { header: "담당자" },
  { header: "최종수정일" },
  { header: "상태" },
];

/** 교육부 제출자료 현황 — live from the 증빙자료 관리대장 (sheet 15). */
export function HistDocsTable() {
  const [rows, setRows] = React.useState<EvidenceRow[]>([]);
  React.useEffect(() => {
    getEvidence().then((r) => setRows(r.items)).catch(() => {});
  }, []);

  return (
    <DataTable
      columns={DOC_COLUMNS}
      rows={rows}
      unit="건"
      renderRow={(d) => (
        <>
          <td>{d.title}</td>
          <td>{d.indicator}</td>
          <td>{d.manager}</td>
          <td>{d.last_modified}</td>
          <td>
            <Pill tone={d.tone}>{d.status_label}</Pill>
          </td>
        </>
      )}
    />
  );
}

