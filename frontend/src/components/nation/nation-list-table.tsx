"use client";

import * as React from "react";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { DataTable, type Column } from "@/components/common/data-table";
import { Pill } from "@/components/common/pill";
import { getNationList, NATION_STATUS_TONE, type NationListRow } from "@/data/nation";

const COLUMNS: Column[] = [
  { header: "학번" },
  { header: "이름" },
  { header: "국적" },
  { header: "학과" },
  { header: "학적상태" },
];

const NATION_FILTER = ["중국", "베트남", "우즈베키스탄", "몽골"];

export function NationListTable() {
  const [rows, setRows] = React.useState<NationListRow[]>([]);
  const [nation, setNation] = React.useState("all");
  const [query, setQuery] = React.useState("");

  React.useEffect(() => {
    getNationList().then(setRows);
  }, []);

  const filtered = rows.filter((r) => {
    if (nation !== "all" && r.nation !== nation) return false;
    const q = query.trim();
    if (q && !r.id.includes(q) && !r.name.toLowerCase().includes(q.toLowerCase())) return false;
    return true;
  });

  return (
    <>
      <div className="mb-[14px] flex flex-wrap items-center gap-[9px]">
        <Select value={nation} onValueChange={setNation}>
          <SelectTrigger className="w-auto min-w-[120px] text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all" className="text-xs">전체 국적</SelectItem>
            {NATION_FILTER.map((n) => (
              <SelectItem key={n} value={n} className="text-xs">{n}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="학번 또는 이름 검색"
          className="min-w-[170px] flex-1 text-xs"
        />
      </div>

      <DataTable
        columns={COLUMNS}
        rows={filtered}
        renderRow={(r) => (
          <>
            <td>{r.id}</td>
            <td>{r.name}</td>
            <td>{r.nation}</td>
            <td>{r.dept}</td>
            <td>
              <Pill tone={NATION_STATUS_TONE[r.status]}>{r.status}</Pill>
            </td>
          </>
        )}
      />
    </>
  );
}
