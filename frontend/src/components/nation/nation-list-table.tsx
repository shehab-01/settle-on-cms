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
import {
  CURRENT_STATUSES,
  getNationList,
  NATION_STATUS_TONE,
  type NationListRow,
} from "@/data/nation";

const COLUMNS: Column[] = [
  { header: "학번" },
  { header: "이름" },
  { header: "국적" },
  { header: "학과" },
  { header: "학적상태" },
];

type Scope = "current" | "all";

export function NationListTable() {
  const [rows, setRows] = React.useState<NationListRow[]>([]);
  const [scope, setScope] = React.useState<Scope>("current");
  const [nation, setNation] = React.useState("all");
  const [query, setQuery] = React.useState("");

  React.useEffect(() => {
    getNationList().then(setRows).catch(() => setRows([]));
  }, []);

  const inScope = rows.filter((r) => scope === "all" || CURRENT_STATUSES.includes(r.status));

  // the nationalities in scope, most students first
  const counts = new Map<string, number>();
  for (const r of inScope) counts.set(r.nation, (counts.get(r.nation) ?? 0) + 1);
  const nations = [...counts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "ko"))
    .map(([n, c]) => ({ nation: n, count: c }));
  // a nationality with no student in the chosen 학적 falls back to 전체 국적
  const nationValue = nation === "all" || counts.has(nation) ? nation : "all";

  const filtered = inScope.filter((r) => {
    if (nationValue !== "all" && r.nation !== nationValue) return false;
    const q = query.trim();
    if (q && !r.id.includes(q) && !r.name.toLowerCase().includes(q.toLowerCase())) return false;
    return true;
  });

  return (
    <>
      <div className="mb-[14px] flex flex-wrap items-center gap-[9px]">
        <Select value={scope} onValueChange={(v) => setScope(v as Scope)}>
          <SelectTrigger className="w-auto min-w-[140px] text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="current" className="text-xs">재적 (재학·휴학)</SelectItem>
            <SelectItem value="all" className="text-xs">전체 학적</SelectItem>
          </SelectContent>
        </Select>
        <Select value={nationValue} onValueChange={setNation}>
          <SelectTrigger className="w-auto min-w-[120px] text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all" className="text-xs">전체 국적</SelectItem>
            {nations.map((n) => (
              <SelectItem key={n.nation} value={n.nation} className="text-xs">
                {n.nation} ({n.count}명)
              </SelectItem>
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
              <Pill tone={NATION_STATUS_TONE[r.status] ?? "slate"}>{r.status}</Pill>
            </td>
          </>
        )}
      />
    </>
  );
}
