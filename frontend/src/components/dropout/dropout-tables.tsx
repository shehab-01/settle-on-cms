"use client";

import * as React from "react";

import { DataTable, type Column } from "@/components/common/data-table";
import { Pill } from "@/components/common/pill";
import { getDropoutList, getDropoutRiskList } from "@/lib/api/dropout";
import type { DropoutRow, DropoutRiskRow } from "@/data/dropout";

const LIST_COLUMNS: Column[] = [
  { header: "학번" },
  { header: "이름" },
  { header: "국적" },
  { header: "학과" },
  { header: "학적변동일" },
  { header: "구분" },
  { header: "소명 (C-1)" },
];

export function DropoutListTable() {
  const [rows, setRows] = React.useState<DropoutRow[]>([]);
  React.useEffect(() => {
    getDropoutList().then(setRows);
  }, []);

  return (
    <DataTable
      columns={LIST_COLUMNS}
      rows={rows}
      renderRow={(r) => (
        <>
          <td>{r.id}</td>
          <td>{r.name}</td>
          <td>{r.nation}</td>
          <td>{r.dept}</td>
          <td>{r.date}</td>
          <td>
            <Pill tone={r.tone}>{r.reason}</Pill>
          </td>
          <td>{r.claim ? <Pill tone={r.claimTone}>{r.claim}</Pill> : <span className="text-slate-400">-</span>}</td>
        </>
      )}
    />
  );
}

const RISK_COLUMNS: Column[] = [
  { header: "학번" },
  { header: "이름" },
  { header: "출석률" },
  { header: "학사경고" },
  { header: "위험도" },
];

export function DropoutRiskTable() {
  const [rows, setRows] = React.useState<DropoutRiskRow[]>([]);
  React.useEffect(() => {
    getDropoutRiskList().then(setRows);
  }, []);

  return (
    <DataTable
      columns={RISK_COLUMNS}
      rows={rows}
      renderRow={(r) => (
        <>
          <td>{r.id}</td>
          <td>{r.name}</td>
          <td>{r.attendance}%</td>
          <td>{r.warnings}회</td>
          <td>
            <Pill tone={r.tone}>{r.level}</Pill>
          </td>
        </>
      )}
    />
  );
}
