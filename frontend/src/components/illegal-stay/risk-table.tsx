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
import { getIllegalRiskList } from "@/lib/api/illegal-stay";
import type { IllegalRiskRow } from "@/data/illegal-stay";

const COLUMNS: Column[] = [
  { header: "학번" },
  { header: "이름" },
  { header: "국적" },
  { header: "비자유형" },
  { header: "체류만료일" },
  { header: "상태" },
];

export function IllegalRiskTable() {
  const [rows, setRows] = React.useState<IllegalRiskRow[]>([]);
  const [status, setStatus] = React.useState("all");
  const [query, setQuery] = React.useState("");

  React.useEffect(() => {
    getIllegalRiskList().then(setRows);
  }, []);

  const filtered = rows.filter((r) => {
    if (status === "confirmed" && r.status.label !== "불법체류확정") return false;
    if (status === "imminent" && !r.status.label.includes("체류만료임박")) return false;
    const q = query.trim();
    if (q && !r.id.includes(q) && !r.name.toLowerCase().includes(q.toLowerCase())) return false;
    return true;
  });

  return (
    <>
      <div className="mb-[14px] flex flex-wrap items-center gap-[9px]">
        <Select value={status} onValueChange={setStatus}>
          <SelectTrigger className="w-auto min-w-[120px] text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all" className="text-xs">전체 상태</SelectItem>
            <SelectItem value="imminent" className="text-xs">체류만료임박</SelectItem>
            <SelectItem value="confirmed" className="text-xs">불법체류확정</SelectItem>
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
            <td>{r.visa}</td>
            <td>
              {r.expDateDanger ? (
                <span className="font-bold text-red">{r.expDate}</span>
              ) : (
                r.expDate
              )}
            </td>
            <td>
              <Pill tone={r.status.tone}>{r.status.label}</Pill>
            </td>
          </>
        )}
      />
    </>
  );
}
