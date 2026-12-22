"use client";

import * as React from "react";

import { DataTable, type Column } from "@/components/common/data-table";
import { Pill } from "@/components/common/pill";
import { getTuitionList, type TuitionRow } from "@/data/tuition";

const COLUMNS: Column[] = [
  { header: "학번" },
  { header: "이름" },
  { header: "국적" },
  { header: "학기" },
  { header: "등록금 고지액" },
  { header: "반영 장학금" },
  { header: "실부담률" },
];

export function TuitionListTable() {
  const [rows, setRows] = React.useState<TuitionRow[]>([]);
  React.useEffect(() => {
    getTuitionList().then(setRows);
  }, []);

  return (
    <DataTable
      columns={COLUMNS}
      rows={rows}
      unit="건"
      renderRow={(r) => (
        <>
          <td>{r.id}</td>
          <td>{r.name}</td>
          <td>{r.nation}</td>
          <td>{r.semester}</td>
          <td>{r.paid}만원</td>
          <td>{r.scholarship}만원</td>
          <td>
            <Pill tone="amber">{r.burden}%</Pill>
          </td>
        </>
      )}
    />
  );
}
