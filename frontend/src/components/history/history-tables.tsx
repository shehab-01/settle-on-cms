"use client";

import { DataTable, type Column } from "@/components/common/data-table";
import { Pill } from "@/components/common/pill";
import { HIST_DOCS, HIST_REQUESTS } from "@/data/history";

const DOC_COLUMNS: Column[] = [
  { header: "자료명" },
  { header: "관련 지표" },
  { header: "담당자" },
  { header: "최종수정일" },
  { header: "상태" },
];

export function HistDocsTable() {
  return (
    <DataTable
      columns={DOC_COLUMNS}
      rows={HIST_DOCS}
      unit="건"
      renderRow={(d) => (
        <>
          <td>{d.name}</td>
          <td>{d.indicator}</td>
          <td>{d.owner}</td>
          <td>{d.date}</td>
          <td>
            <Pill tone={d.status === "작성 완료" ? "green" : "red"}>{d.status}</Pill>
          </td>
        </>
      )}
    />
  );
}

const REQ_COLUMNS: Column[] = [
  { header: "접수일" },
  { header: "요청 내용" },
  { header: "관련 지표" },
  { header: "처리기한" },
  { header: "상태" },
];

export function HistRequestTable() {
  return (
    <DataTable
      columns={REQ_COLUMNS}
      rows={HIST_REQUESTS}
      unit="건"
      renderRow={(r) => (
        <>
          <td>{r.date}</td>
          <td>{r.content}</td>
          <td>{r.indicator}</td>
          <td>{r.deadline}</td>
          <td>
            <Pill tone={r.status.tone}>{r.status.label}</Pill>
          </td>
        </>
      )}
    />
  );
}
