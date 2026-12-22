"use client";

import * as React from "react";

import { DataTable, type Column } from "@/components/common/data-table";
import { Pill } from "@/components/common/pill";
import { getLaweduList, type LaweduRow } from "@/data/law-education";

const COLUMNS: Column[] = [
  { header: "학번" },
  { header: "이름" },
  { header: "국적" },
  { header: "이수 여부" },
  { header: "사유" },
];

export function LaweduListTable() {
  const [rows, setRows] = React.useState<LaweduRow[]>([]);
  React.useEffect(() => {
    getLaweduList().then(setRows);
  }, []);

  return (
    <DataTable
      columns={COLUMNS}
      rows={rows}
      renderRow={(r) => (
        <>
          <td>{r.id}</td>
          <td>{r.name}</td>
          <td>{r.nation}</td>
          <td>
            {r.completed ? (
              <Pill tone="green">이수완료</Pill>
            ) : (
              <Pill tone="red">미이수</Pill>
            )}
          </td>
          <td className="text-slate-500">{r.reason}</td>
        </>
      )}
    />
  );
}
