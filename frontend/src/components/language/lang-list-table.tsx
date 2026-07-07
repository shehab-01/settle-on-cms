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
import { getLangList, type LangRow } from "@/data/language";

const COLUMNS: Column[] = [
  { header: "학번" },
  { header: "이름" },
  { header: "구분" },
  { header: "현재 등급" },
  { header: "요구 등급" },
];

export function LangListTable() {
  const [rows, setRows] = React.useState<LangRow[]>([]);
  const [group, setGroup] = React.useState("all");
  const [query, setQuery] = React.useState("");

  React.useEffect(() => {
    getLangList().then(setRows);
  }, []);

  const filtered = rows.filter((r) => {
    if (group === "new" && !r.isNew) return false;
    if (group === "enrolled" && r.isNew) return false;
    const q = query.trim();
    if (q && !r.id.includes(q) && !r.name.toLowerCase().includes(q.toLowerCase())) return false;
    return true;
  });

  return (
    <>
      <div className="mb-[14px] flex flex-wrap items-center gap-[9px]">
        <Select value={group} onValueChange={setGroup}>
          <SelectTrigger className="w-auto min-w-[120px] text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all" className="text-xs">전체</SelectItem>
            <SelectItem value="new" className="text-xs">신입생</SelectItem>
            <SelectItem value="enrolled" className="text-xs">재학생</SelectItem>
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
            <td>
              <Pill tone="blue">{r.type}</Pill>
            </td>
            <td>
              <span className={r.below ? "text-red" : "text-green"}>{r.current}</span>
            </td>
            <td>{r.required}</td>
          </>
        )}
      />
    </>
  );
}
